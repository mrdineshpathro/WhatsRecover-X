"""Synthetic device responses; never call a real ADB server."""

import io
import json
import os
import subprocess
import zipfile
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

from cli.commands import app
from core import adb_manager as adb
from core.recovery_engine import recover
from core.roots import approved, candidates, guard, identity, owner
from core.scan_options import Filters
from core.storage_scanner import inventory, source
from database.index import files, roots, scan_report
from reports.writer import write


@pytest.fixture
def phone(monkeypatch):
    monkeypatch.setattr(adb, "devices", lambda: {"usb": "device"})
    return adb.Phone("usb")


def test_roots_and_aliases(phone, monkeypatch):
    assert len(phone.roots) == 8
    assert len(candidates(business=True)) == 4
    assert all("w4b" in r or "Business" in r for r in candidates(business=True))
    assert "/sdcard/Android/media/com.whatsapp" in phone.roots
    assert "/storage/emulated/0/WhatsApp Business" in phone.roots
    monkeypatch.setattr(phone, "probe", lambda _: "accessible")
    listing = Mock(side_effect=lambda root: ([root + "/nested/.file"], False))
    monkeypatch.setattr(phone, "listing", listing)
    assert len(list(phone.paths())) == listing.call_count == 4
    assert list(phone.access.values()).count("alias") == 4
    assert identity("/sdcard/WhatsApp/x") == identity("/storage/emulated/0/WhatsApp/x")
    assert identity("/sdcard/WhatsApp/x") != identity("/storage/ABCD-1234/WhatsApp/x")


def test_partial_alias_and_denial(phone, monkeypatch):
    monkeypatch.setattr(
        phone, "probe", lambda r: "accessible" if r.endswith("/WhatsApp") else "denied"
    )

    def listing(root):
        if root.startswith("/sdcard"):
            return [root + "/a"], True
        return [root + "/a", root + "/b"], False

    monkeypatch.setattr(phone, "listing", listing)
    assert list(phone.paths()) == [
        "/sdcard/WhatsApp/a",
        "/storage/emulated/0/WhatsApp/b",
    ]
    assert phone.access["/sdcard/WhatsApp"] == "partial"
    assert phone.access["/sdcard/WhatsApp Business"] == "denied"


@pytest.mark.parametrize(
    "bad",
    [
        "/sdcard",
        "/sdcard/Download",
        "/storage/ABCD-1234",
        "/data/data/com.whatsapp",
        "/storage/emulated/10/WhatsApp",
        "/sdcard/WhatsApp/../../data",
        "/sdcard/Android/data/com.whatsapp",
        "/storage/ABCD-1234/Android/media/com.other",
        "/sdcard//WhatsApp",
        "/sdcard/Download/../secret",
        "/sdcard/WhatsAppFake",
        "/sdcard/Exports/./x",
        "/sdcard/Download/a\0b",
    ],
)
def test_unsafe_grants(bad):
    with pytest.raises(ValueError):
        approved(bad)


def test_no_implicit_grants(phone, monkeypatch):
    monkeypatch.setattr(
        phone,
        "shell",
        lambda c: "public:1,2 mounted ABCD-1234\npublic:2,3 unmounted CDEF-1234",
    )
    assert phone.volumes() == ["/storage/ABCD-1234"]
    for path in [
        "/storage/ABCD-1234/WhatsApp/Media/file",
        "/sdcard/Download/Chats/export.txt",
        "/sdcard/WhatsApp BusinessFake/file",
        "/sdcard/WhatsApp/../x",
    ]:
        with pytest.raises(ValueError):
            phone.stat(path)
    assert approved("/storage/ABCD-1234/WhatsApp/") == "/storage/ABCD-1234/WhatsApp"
    assert approved("/sdcard/Documents/Chat Backup") == "/sdcard/Documents/Chat Backup"
    with pytest.raises(ValueError):
        approved("/sdcard/Download/Chats", business=True)
    with pytest.raises(ValueError):
        phone.listing("/sdcard")


@pytest.mark.skipif(os.name == "nt", reason="Uses POSIX sh to exercise remote quoting")
def test_canonical_guard_and_special_filenames(tmp_path):
    path = "/sdcard/WhatsApp/a 'file' $(touch injected) ; *\n中文\n"
    # realpath is stubbed, but the remote quoting and comparison run in a real shell.
    cmd = 'realpath() { printf "%s\\n" "$canonical"; }; ' + guard(path)
    for value, allowed in [
        (path, True),
        (path.replace("/sdcard", "/storage/emulated/0"), True),
        (path.rstrip(), False),
        ("/data/data/com.whatsapp/x", False),
    ]:
        result = subprocess.run(
            ["sh", "-c", cmd], env={**os.environ, "canonical": value}, cwd=tmp_path
        )
        assert (result.returncode == 0) == allowed
        assert not (tmp_path / "injected").exists()


def test_nul_listing_rejects_escape(phone, monkeypatch):
    root = "/sdcard/WhatsApp"
    valid = root + "/media/quote'\n$(unknown).jpg"
    response = Mock(
        returncode=1,
        stdout=(valid + "\0" + root + "/../bad\0" + root + "X/file\0").encode(),
        stderr=b"Permission denied",
    )
    monkeypatch.setattr(adb.subprocess, "run", lambda *a, **k: response)
    assert phone.listing(root) == ([valid], True)
    response.stdout = b"truncated"
    response.returncode = 0
    with pytest.raises(OSError):
        phone.listing(root)


def test_inaccessible_scan(phone, monkeypatch):
    monkeypatch.setattr(adb.Phone, "probe", lambda self, root: "denied")
    monkeypatch.setattr(
        adb.Phone, "listing", lambda *_: pytest.fail("must not enumerate denied roots")
    )
    sid = inventory(serial="usb")
    assert not files(sid)
    assert len(roots(sid)) == 8 and all(r["access"] == "denied" for r in roots(sid))
    assert scan_report(sid)[0]["scan_status"] == "No accessible roots"


def test_grant_incremental_filters_and_verified_export(phone, monkeypatch, tmp_path):
    root = "/storage/ABCD-1234/WhatsApp"
    name = root + "/.Statuses/Private/Sent/msgstore-2025-02-28.1.db.crypt15"
    stamp = int(datetime(2025, 3, 1, 18).timestamp())
    reads = []
    monkeypatch.setattr(
        adb.Phone, "probe", lambda _, r: "accessible" if r == root else "missing"
    )
    monkeypatch.setattr(
        adb.Phone,
        "listing",
        lambda _, r: ([name, root + "/large.jpg", root + "/skipped.txt"], False),
    )
    monkeypatch.setattr(
        adb.Phone, "stat", lambda _, p: (3 if p == name else 500, stamp)
    )

    @contextmanager
    def read(self, path):
        owner(path, self.roots)
        reads.append(path)
        yield io.BytesIO(b"abc"), 3, stamp

    monkeypatch.setattr(adb.Phone, "open", read)
    filters = Filters.load(
        extensions=".CRYPT15,jpg",
        min_bytes=3,
        max_bytes=3,
        from_date="2025-03-01",
        to_date="2025-03-01",
    )
    options = {"serial": "usb", "extra_roots": (root,), "filters": filters}
    first = inventory(**options)
    rows = files(first)
    assert len(rows) == 1
    r = rows[0]
    assert r["classification"] == "Encrypted backups"
    assert r["backup_date"] == "2025-02-28" and r["backup_version"] == "crypt15"
    assert set(r["flags"].split("; ")) == {
        "Hidden",
        "Sent",
        "Private",
        "Status",
        "Legacy",
        "Removable",
    }
    second = inventory(**options, mode="incremental")
    assert files(second)[0]["sha256"] == r["sha256"]
    assert files(second)[0]["from_scan"] == first
    assert "Cached" in files(second)[0]["flags"]
    assert reads == [name]
    assert recover(rows, tmp_path / "export")[0]["recovery"] == "Verified"
    assert (tmp_path / "export" / r["rel"]).read_bytes() == b"abc"
    with pytest.raises(ValueError):
        with source(dict(r, path="/sdcard/WhatsApp/not-granted.txt")):
            pytest.fail()
    assert not files(inventory(serial="usb"))


def test_retry_and_revocation(phone, monkeypatch):
    states = iter([{"other": "device"}, {"usb": "device"}, {"usb": "unauthorized"}])
    monkeypatch.setattr(adb, "devices", lambda: next(states))
    monkeypatch.setattr(adb.time, "sleep", lambda _: None)
    action = Mock(side_effect=[OSError("disconnect"), b"ok", OSError("revoked")])
    assert phone.retry(action) == b"ok"
    with pytest.raises(PermissionError):
        phone.retry(action)
    with pytest.raises(ConnectionError):
        phone.retry(action)
    assert action.call_count == 3


def test_classification_and_reports(tree, tmp_path):
    with zipfile.ZipFile(tree / "chat.zip", "w") as archive:
        archive.write(tree / "chat.txt", "chat.txt")
    sid = inventory(tree)
    rows = files(sid)
    assert sum("Exported conversations" in r["classification"] for r in rows) == 2
    assert sum("Surviving media copies" in r["classification"] for r in rows) == 2
    assert sum("Duplicate files" in r["classification"] for r in rows) == 2
    assert any("Corrupted files" in r["classification"] for r in rows)
    for fmt in ["pdf", "html", "json", "csv"]:
        assert write(scan_report(sid), tmp_path / f"scan.{fmt}").stat().st_size > 100
    assert json.loads((tmp_path / "scan.json").read_text())[0]["scan"] == sid


def test_cli_report_and_filter_config(tree, tmp_path):
    config = tmp_path / "rules.json"
    config.write_text('{"extensions":"jpg","max_bytes":0}')
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "scan",
            "--folder",
            str(tree),
            "--config",
            str(config),
            "--max-bytes",
            "20000",
        ],
    )
    assert result.exit_code == 0, result.output
    assert len(files()) == 2
    dest = tmp_path / "scan.json"
    assert runner.invoke(app, ["scan-report", "--output", str(dest)]).exit_code == 0
    assert json.loads(dest.read_text())[-1]["record"] == "root"
    config.write_text('{"approve_root":"/sdcard"}')
    with pytest.raises(ValueError):
        Filters.load(config)
    with pytest.raises(ValueError):
        Filters.load(min_bytes=3, max_bytes=2)
    with pytest.raises(ValueError):
        Filters.load(from_date="2026-02-29")


@pytest.mark.skipif(os.name == "nt", reason="Requires host POSIX tools")
def test_shell_roundtrip(tmp_path, monkeypatch):
    """Run the actual read commands against an isolated, synthetic shared tree."""
    import core.roots as policy

    base = tmp_path / "internal"
    alias = tmp_path / "alias"
    alias.symlink_to(base, target_is_directory=True)
    monkeypatch.setattr(policy, "INTERNAL", (str(base), str(alias)))
    root = base / "Android/media/com.whatsapp"
    folder = root / "WhatsApp/Media/.Statuses"
    folder.mkdir(parents=True)
    media = folder / "odd ' x; $(touch injected)\n .txt"
    media.write_bytes(b"hello\0there")
    secret = tmp_path / "outside"
    secret.mkdir()
    (secret / "secret").write_text("not authorized")
    (root / "escape").symlink_to(secret, target_is_directory=True)
    (root / "link").symlink_to(secret / "secret")
    adb_path = tmp_path / "adb"
    adb_path.write_text("""#!/bin/sh
if [ "$1" = devices ]; then printf 'List of devices attached\\nusb\\tdevice\\n'; exit; fi
[ "$1" = -s ] && [ "$2" = usb ] && [ "$3" = shell ] || exit 99
shift 3
if [ "$1" = -T ]; then shift; fi
[ "$#" = 1 ] || exit 98
exec /bin/sh -c "$1"
""")
    adb_path.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    monkeypatch.chdir(tmp_path)
    sid = inventory(serial="usb")
    rows = files(sid)
    assert [r["path"] for r in rows] == [str(media)]
    assert rows[0]["size"] == 11 and "Status" in rows[0]["flags"]
    assert recover(rows, tmp_path / "out")[0]["recovery"] == "Verified"
    with pytest.raises(OSError):
        adb.Phone("usb").stat(str(root / "escape/secret"))
    assert not (tmp_path / "injected").exists()
    assert any(r["access"] == "alias" for r in roots(sid))


def test_control_pause_and_cancel():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from core.storage_scanner import Control

    control = Control()
    ready = Event()

    def task():
        ready.set()
        control.check()
        return "resumed"

    with ThreadPoolExecutor(max_workers=1) as pool:
        control.pause()
        pending = pool.submit(task)
        try:
            assert ready.wait(1) and not pending.done()
        finally:
            control.resume()
        assert pending.result(timeout=2) == "resumed"
        control.pause()
        pending = pool.submit(task)
        control.stop()
        with pytest.raises(InterruptedError):
            pending.result(timeout=2)


def test_phone_permission_and_filter_error(phone, monkeypatch):
    root = "/sdcard/Android/media/com.whatsapp.w4b"
    monkeypatch.setattr(
        adb.Phone, "probe", lambda _, r: "accessible" if root == r else "missing"
    )
    monkeypatch.setattr(
        adb.Phone,
        "listing",
        lambda *_: ([root + "/WhatsApp Business/Media/.thumbnails/broken.jpg"], False),
    )
    monkeypatch.setattr(adb.Phone, "shell", lambda *args: "denied")
    sid = inventory(serial="usb", business=True, filters=Filters.load(min_bytes=1))
    [r] = files(sid)
    assert r["classification"] == "Inaccessible files" and not r["sha256"]
    assert r["details"] == "PermissionError"
    assert "Business" in r["flags"] and "Thumbnail" in r["flags"]
    assert scan_report(sid)[0]["scan_status"] == "Complete with errors"


def test_approved_export_and_sd_subfolder(phone, monkeypatch):
    sd = "/storage/ABCD-1234/Android/media/com.whatsapp"
    nested = sd + "/WhatsApp/Media"
    export = "/sdcard/Download/Chat exports"
    phone = adb.Phone("usb", (nested, sd, export))
    monkeypatch.setattr(
        phone,
        "probe",
        lambda path: "accessible" if path in (sd, nested, export) else "missing",
    )
    listing = Mock(
        side_effect=lambda r: (
            [nested + "/a.jpg"] if r == sd else [r + "/chat.txt"],
            False,
        )
    )
    monkeypatch.setattr(phone, "listing", listing)
    assert set(phone.paths()) == {nested + "/a.jpg", export + "/chat.txt"}
    assert listing.call_count == 2


def test_cli_approval_and_root_report(phone, monkeypatch, tmp_path):
    grant = "/sdcard/Download/Chat backup"
    other = "/storage/000A-BCD0/WhatsApp Business"
    monkeypatch.setattr(
        adb.Phone,
        "probe",
        lambda _, root: "accessible" if root in (grant, other) else "missing",
    )
    monkeypatch.setattr(adb.Phone, "volumes", lambda _: ["/storage/000A-BCD0"])
    monkeypatch.setattr(adb.Phone, "listing", lambda *_: ([], False))
    runner = CliRunner()
    options = ["--serial", "usb", "--approve-root", grant, "--approve-root", other]
    result = runner.invoke(app, ["roots", *options])
    assert result.exit_code == 0 and grant in result.output
    result = runner.invoke(app, ["scan", *options])
    assert result.exit_code == 0, result.output
    assert {r["path"] for r in scan_report() if r["status"] == "accessible"} == {
        grant,
        other,
    }
    result = runner.invoke(app, ["scan", "--serial", "usb"])
    assert result.exit_code != 0
    assert scan_report()[0]["scan_status"] == "No accessible roots"
