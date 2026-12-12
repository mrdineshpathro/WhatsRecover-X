import hashlib
import io
import json
import zipfile
from contextlib import contextmanager

import pytest
import pyzipper
from PIL import Image
from typer.testing import CliRunner

from ai.ollama_client import ask, ocr
from cli.commands import app
from core import adb_manager as adb
from core.chat_parser import old_messages, read_chat
from core.media_repair import repair
from core.recovery_engine import recover, safe, target
from core.storage_scanner import Control, duplicates, inventory, missing
from database.index import files, history
from reports.writer import FORMATS, write


def test_inventory(tree):
    rows = files(inventory(tree, mode="deep"))
    assert len(rows) == 6
    by_name = {r["rel"]: r for r in rows}
    assert by_name["bad.png"]["status"].startswith("Corrupt")
    assert by_name["empty"]["status"] == "Empty"
    assert by_name["msgstore.db.crypt15"]["status"] == "Encrypted backup"
    data = (tree / "copy.jpg").read_bytes()
    row = by_name["copy.jpg"]
    assert (
        row["sha256"] == hashlib.sha256(data).hexdigest()
        and row["md5"] == hashlib.md5(data).hexdigest()
    )
    assert json.loads(row["details"])["height"] == 34
    assert len(duplicates(rows)) == len(duplicates(rows, True)) == 2
    (tree / "bad.png").unlink()
    assert missing(rows, files(inventory(tree))) == [by_name["bad.png"]]


@pytest.mark.parametrize("mode,count", [("media", 3), ("quick", 5), ("backups", 1)])
def test_modes(tree, mode, count):
    assert len(files(inventory(tree, mode=mode))) == count


def test_transfer(tree, tmp_path):
    rows = files(inventory(tree))
    dest = tmp_path / "recovered"
    with pytest.raises(ValueError):
        recover(rows, tree / "export")
    assert all(r["recovery"] == "Verified" for r in recover(rows, dest))
    assert all(r["recovery"] == "Already verified" for r in recover(rows, dest))
    assert (dest / "Media/Sent/one.jpg").read_bytes() == (
        tree / "copy.jpg"
    ).read_bytes()
    (dest / "empty").write_text("other")
    assert sum(bool(r["error"]) for r in recover(rows, dest)) == 1
    assert (dest / "empty").read_text() == "other"
    changed = next(r for r in rows if r["rel"] == "bad.png")
    (tree / "bad.png").write_text("changed")
    assert recover([changed], tmp_path / "second")[0]["recovery"] == "Failed"
    assert not (tmp_path / "second/bad.png").exists()


@pytest.mark.parametrize("password", [None, b"synthetic-secret"])
def test_zip(tree, tmp_path, password):
    rows = files(inventory(tree))
    dest = tmp_path / "copy.zip"
    recover(rows, dest, password=password)
    with pyzipper.AESZipFile(dest) as z:
        if password:
            with pytest.raises(RuntimeError):
                z.read("copy.jpg")
            z.setpassword(password)
        assert z.read("copy.jpg") == (tree / "copy.jpg").read_bytes()
    with pytest.raises(FileExistsError):
        recover(rows, dest, password=password)


@pytest.mark.parametrize("ext", FORMATS)
def test_reports(tree, tmp_path, ext):
    recover(files(inventory(tree)), tmp_path / "out")
    rows = history()
    assert rows[0]["created"] and rows[0]["sha256"]
    dest = write(rows, tmp_path / ("report." + ext))
    assert dest.stat().st_size > 100
    with pytest.raises(FileExistsError):
        write(rows, dest)


def test_safe_text(tmp_path):
    rows = [{"sender": "=evil", "message": "<script>bad</script>"}]
    assert b"<script>" not in write(rows, tmp_path / "a.html").read_bytes()
    assert b"'=evil" in write(rows, tmp_path / "a.csv").read_bytes()


def test_chat(tree, tmp_path):
    rows = read_chat(tree / "chat.txt")
    assert len(rows) == 2 and rows[0]["message"].endswith("🎉\nsecond line")
    assert old_messages(rows, rows[1:]) == rows[:1]
    p = tmp_path / "chat.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.write(tree / "chat.txt", "_chat.txt")
        z.writestr("one.jpg", b"image")
    assert read_chat(p)[1]["attachment"] == "one.jpg"


@pytest.mark.parametrize("name", ["../x", "/tmp/y", "C:\\users\\z", "a\\..\\x"])
def test_archive_traversal(name, tmp_path):
    p = tmp_path / "bad.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("chat.txt", "12/1/25, 05:14 - Alex: ok")
        z.writestr(name, b"bad")
    with pytest.raises(ValueError):
        read_chat(p)


def test_links(tmp_path, tree):
    assert safe("NUL.txt") == "_NUL.txt"
    with pytest.raises(ValueError):
        target(tmp_path, "../x")
    try:
        (tree / "link").symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip("No symlink support")
    with pytest.raises(ValueError):
        target(tree, "link/out")
    assert len(files(inventory(tree))) == 6


def test_repair(tree, tmp_path):
    for action, suffix in [("image", ".png"), ("thumbnail", ".jpg")]:
        p = repair(tree / "copy.jpg", tmp_path / ("copy" + suffix), action)
        Image.open(p).verify()
    with pytest.raises(OSError):
        repair(tree / "bad.png", tmp_path / "no.png", "image")


def test_devices(monkeypatch):
    monkeypatch.setattr(
        adb,
        "run",
        lambda *args: (
            "List of devices attached\nA\tdevice\nB\tunauthorized\nC\toffline"
        ),
    )
    assert adb.devices() == {"A": "device", "B": "unauthorized", "C": "offline"}
    for serial in ["B", "C", "D"]:
        with pytest.raises(PermissionError):
            adb.Phone(serial)
    with pytest.raises(ValueError):
        adb.connect("x; echo x")
    with pytest.raises(ValueError):
        with adb.Phone("A").open("/sdcard/WhatsApp/../../private"):
            pytest.fail()


def test_phone(monkeypatch, tmp_path):
    monkeypatch.setattr(adb, "devices", lambda: {"A": "device"})
    monkeypatch.setattr(
        adb.Phone,
        "paths",
        lambda *_: ["/sdcard/WhatsApp/test.txt", "/sdcard/WhatsApp/bad.txt"],
    )

    @contextmanager
    def fake(self, path):
        yield io.BytesIO(b"abc"), (4 if "bad" in path else 3), 1234567890

    monkeypatch.setattr(adb.Phone, "open", fake)
    rows = files(inventory(serial="A"))
    assert rows[1]["status"] == "Unreadable"
    monkeypatch.setattr(adb, "devices", lambda: {})
    assert recover(rows[:1], tmp_path / "out")[0]["error"] == "PermissionError"


def test_scale_cancel(tree):
    for i in range(1000):
        (tree / f"{i}.txt").write_text(str(i))
    assert len(files(inventory(tree))) == 1006
    control = Control()
    control.stop()
    with pytest.raises(InterruptedError):
        inventory(tree, control=control)


def test_cli(tree, tmp_path):
    runner = CliRunner()
    for args in [
        ["scan", "--folder", str(tree), "--deep"],
        ["search", "copy"],
        ["duplicates"],
        ["recover", "--type", "images", "--output", str(tmp_path / "export")],
        ["report", "--format", "json", "--output", str(tmp_path / "r.json")],
        ["import-chat", str(tree / "chat.txt")],
    ]:
        res = runner.invoke(app, args)
        assert res.exit_code == 0, (res.output, res.exception)
    assert len(json.loads((tmp_path / "r.json").read_text())) == 3


def test_local_tools(monkeypatch, tree):
    from unittest.mock import MagicMock

    conn = MagicMock()
    response = conn.getresponse.return_value
    response.status = 200
    response.read.side_effect = [
        b'{"model_info":{"ok":true}}',
        b'{"response":"local"}',
        b'{"remote_host":"cloud"}',
    ]
    monkeypatch.setattr(
        "http.client.HTTPConnection",
        lambda host, port, timeout: conn if host == "127.0.0.1" else pytest.fail(),
    )
    assert ask("offline", "q", "files") == "local"
    with pytest.raises(ValueError):
        ask("nonlocal", "q", "files")
    monkeypatch.setattr("subprocess.run", lambda *a, **kw: MagicMock(stdout=b"text"))
    assert ocr(tree / "copy.jpg") == "text"


def test_incremental_and_archive(tree, tmp_path, monkeypatch):
    from core.archives import unpack

    before = files(inventory(tree))
    dest = tmp_path / "archive.zip"
    recover(before, dest, password=b"test")
    with pytest.raises(RuntimeError):
        unpack(dest, tmp_path / "wrong", b"wrong")
    assert not (tmp_path / "wrong").exists()
    restored = unpack(dest, tmp_path / "restored", b"test")
    assert not missing(before, files(inventory(restored)))
    monkeypatch.setattr("core.storage_scanner.inspect", lambda *_: pytest.fail())
    assert not missing(before, files(inventory(tree, mode="incremental")))
    bad = tmp_path / "attack.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("..\\outside.txt", b"x")
    with pytest.raises(ValueError):
        unpack(bad, tmp_path / "unsafe")


def test_local_query():
    from datetime import date, datetime

    from ai.semantic_search import find

    rows = [
        {
            "kind": "documents",
            "rel": "test.pdf",
            "modified": datetime(2025, 12, 31, 12).timestamp(),
        }
    ]
    assert find(rows, "Find PDF files from last month", date(2026, 1, 1)) == rows
    assert not find(rows, "Show voice notes from yesterday", date(2026, 1, 1))


def test_ffmpeg(tmp_path):
    tmp_path = tmp_path / "samples"
    tmp_path.mkdir()
    import shutil
    import subprocess

    if not all(shutil.which(c) for c in ("ffmpeg", "ffprobe")):
        pytest.skip("FFmpeg and FFprobe required")
    src = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=64x64:d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=1",
            "-c:v",
            "mpeg4",
            "-c:a",
            "aac",
            str(src),
        ],
        check=True,
    )
    assert repair(src, tmp_path / "out.mp4", "remux").stat().st_size
    assert repair(src, tmp_path / "audio.wav", "audio").stat().st_size
    assert all(
        "duration" in r["details"] for r in files(inventory(tmp_path, mode="deep"))
    )


def test_embeddings_and_vision(tree, monkeypatch):
    from ai.ollama_client import rank_messages

    def fake(route, payload):
        if route == "show":
            return {"model_info": {"local": True}}
        if route == "generate":
            assert payload["images"][0].startswith("/9j/")
            return {"response": "red"}
        return {
            "embeddings": [
                [1, 0] if "payment" in s else [0, 1] for s in payload["input"]
            ]
        }

    monkeypatch.setattr("ai.ollama_client.post", fake)
    rows = [{"message": "other"}, {"message": "payment"}]
    assert rank_messages("offline", "payment", rows)[0]["message"] == "payment"
    assert ask("offline", "classify", "", tree / "copy.jpg") == "red"


def test_adb_listing_and_quoting(monkeypatch):
    from unittest.mock import MagicMock

    monkeypatch.setattr(adb, "devices", lambda: {"A": "device"})
    phone = adb.Phone("A")
    root = "/sdcard/WhatsApp"
    path = root + "/my 'photo'.jpg"

    def shell(cmd):
        if cmd.startswith("if test"):
            return "accessible" if root + ";" in cmd else "missing"
        if "stat -c" in cmd:
            return "3 1560000000"
        return "ok"

    monkeypatch.setattr(phone, "shell", shell)
    monkeypatch.setattr(
        "subprocess.run",
        lambda *a, **kw: MagicMock(
            stdout=path.encode() + b"\0", returncode=0, stderr=b""
        ),
    )
    assert list(phone.paths()) == [path]
    process = MagicMock()
    process.__enter__.return_value = process
    process.wait.return_value = 0
    mock = MagicMock(return_value=process)
    monkeypatch.setattr("subprocess.Popen", mock)
    with phone.open(path) as (_, size, modified):
        assert size == 3 and modified == 1560000000
    import shlex

    assert shlex.split(mock.call_args.args[0][-1])[-2:] == ["cat", path]
    assert phone.info()["Model"] == "ok"


def test_cancel_and_permission_failure(tree, tmp_path, monkeypatch):
    import core.storage_scanner as scanner

    original = scanner.local

    def denied(path, *args):
        if path.endswith("copy.jpg"):
            raise PermissionError("no access")
        return original(path, *args)

    monkeypatch.setattr(scanner, "local", denied)
    rows = files(inventory(tree))
    assert any(r["details"] == "PermissionError" for r in rows)
    with pytest.raises(OSError):
        recover(rows, tmp_path / "incomplete.zip")
    assert not (tmp_path / "incomplete.zip").exists()
    assert all(r["recovery"] == "Failed" and r["error"] for r in history())
    ctl = Control()
    with pytest.raises(InterruptedError):
        recover(rows, tmp_path / "out", control=ctl, progress=lambda *_: ctl.stop())
