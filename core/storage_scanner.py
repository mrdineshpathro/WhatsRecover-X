"""Bounded parallel inventory with cancellable streaming and verified previews."""

import hashlib
import json
import os
import tempfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from threading import Event

from core.adb_manager import Phone
from core.file_validator import MEDIA, inspect, kind
from core.roots import identity, owner, relative
from core.scan_options import Filters
from database.index import db, files, home, now, query, roots


class Control:
    def __init__(self):
        self.gate = Event()
        self.gate.set()
        self.cancelled = False

    def check(self):
        self.gate.wait()
        if self.cancelled:
            raise InterruptedError("Cancelled")

    def pause(self) -> None:
        if not self.cancelled:
            self.gate.clear()

    def resume(self) -> None:
        self.gate.set()

    def stop(self):
        self.cancelled = True
        self.gate.set()


def stream(src, dst=None, control: Control | None = None) -> tuple:
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    size = 0
    while block := src.read(1024 * 1024):
        if control:
            control.check()
        if dst:
            dst.write(block)
        sha.update(block)
        md5.update(block)
        size += len(block)
    return size, sha.hexdigest(), md5.hexdigest()


@contextmanager
def local(path: str, phone: Phone | None, control: Control | None = None):
    if not phone:
        p = Path(path)
        if p.is_symlink() or not p.is_file():
            raise OSError("Not a regular file")
        yield p
    else:
        with tempfile.TemporaryDirectory() as tmp:
            suffix = PurePosixPath(path).suffix
            p = Path(tmp) / (
                "preview"
                + (suffix if suffix[1:].isalnum() and len(suffix) < 16 else "")
            )

            def fetch():
                with phone.open(path) as (src, expected, modified), p.open("wb") as out:
                    if stream(src, out, control)[0] != expected:
                        raise OSError("Interrupted phone transfer")
                return modified

            modified = phone.retry(fetch)
            os.utime(p, (modified, modified))
            yield p


@contextmanager
def source(row: dict, control: Control | None = None):
    scan = query("select * from scans where id=?", row["scan"])[0]
    if not scan["serial"] and not Path(row["path"]).resolve().is_relative_to(
        Path(scan["root"])
    ):
        raise ValueError("Path left scan root")
    phone = None
    if scan["serial"]:
        grants = roots(row["scan"])
        permitted = tuple(
            r["path"] for r in grants if r["access"] in ("accessible", "partial")
        )
        if grants:
            owner(row["path"], permitted)
        phone = Phone(
            scan["serial"], permitted, check=control.check if control else None
        )
    with local(row["path"], phone, control) as path:
        yield path


def inventory(
    folder: Path | None = None,
    serial: str = "",
    business: bool = False,
    mode: str = "full",
    workers: int = 3,
    progress=None,
    control: Control | None = None,
    *,
    extra_roots: tuple[str, ...] = (),
    filters: Filters | None = None,
) -> int:
    """A scan never writes into a source folder. Missing roots are not empty recoveries."""
    control = control or Control()
    if bool(folder) == bool(serial):
        raise ValueError("Choose one folder or authorized serial")
    filters = filters or Filters()
    if folder and (extra_roots or business):
        raise ValueError("Extra Android roots and Business filtering require ADB")
    phone = (
        Phone(serial, extra_roots, business, filters.reconnect, control.check)
        if serial
        else None
    )
    root = str(folder.resolve(strict=True)) if folder else "/sdcard"
    if folder and not Path(root).is_dir():
        raise NotADirectoryError(root)

    previous = {}
    if mode == "incremental":
        prior = query(
            "select id from scans where root=? and serial=? and status in ('Complete','Complete with errors') order by id desc limit 1",
            root,
            serial,
        )
        if prior:
            previous = {
                (identity(r["path"]) if phone else r["path"]): r
                for r in files(prior[0]["id"])
                if r["sha256"]
            }
    if folder and home().resolve().is_relative_to(Path(root)):
        raise ValueError("Scan a narrower folder outside the application index")

    def walk():
        if phone:
            yield from phone.paths()
            return

        def fail(error):
            raise error

        for d, dirs, names in os.walk(root, onerror=fail):
            control.check()
            dirs[:] = [
                dname
                for dname in dirs
                if not (Path(d) / dname).is_symlink()
                and (Path(d) / dname).resolve().is_relative_to(Path(root))
            ]
            for name in names:
                p = Path(d) / name
                if not p.is_symlink() and p.is_file():
                    yield str(p)

    paths = []
    for path in walk():
        control.check()
        if not filters.matches_name(path):
            continue
        k = kind(path if phone else Path(path).relative_to(root).as_posix())
        if (
            (mode == "quick" and k == "other")
            or (mode == "media" and k not in MEDIA)
            or (mode == "backups" and k != "backups")
        ):
            continue
        paths.append(path)

    def analyze(path):
        control.check()
        rel = relative(path) if phone else Path(path).relative_to(root).as_posix()
        k = kind(rel)
        base = (sid, path, rel, k)
        try:
            cached = previous.get(identity(path) if phone else path)
            if filters.needs_stat or cached:
                if phone:
                    size, modified = phone.retry(lambda: phone.stat(path))
                else:
                    st = Path(path).stat()
                    size, modified = st.st_size, st.st_mtime
                if not filters.matches_stat(size, modified):
                    return None
                if cached and cached["size"] == size and cached["modified"] == modified:
                    keys = (
                        "size",
                        "modified",
                        "sha256",
                        "md5",
                        "mime",
                        "status",
                        "details",
                        "visual",
                    )
                    return (
                        *base,
                        *(cached[key] for key in keys),
                        cached["from_scan"] or cached["scan"],
                    )
            with local(path, phone, control) as p:
                st = p.stat()
                if not filters.matches_stat(st.st_size, st.st_mtime):
                    return None
                with p.open("rb") as src:
                    size, sha, md5 = stream(src, control=control)
                meta = inspect(p, k, mode == "deep")
                if p.stat().st_mtime_ns != st.st_mtime_ns or st.st_size != size:
                    raise OSError("Changed during scan")
                return (*base, size, st.st_mtime, sha, md5, *meta, None)
        except InterruptedError:
            raise
        except Exception as exc:
            return (
                *base,
                0,
                None,
                "",
                "",
                "",
                "Unreadable",
                type(exc).__name__,
                "",
                None,
            )

    with db() as c:
        sid = c.execute(
            "insert into scans(created,root,serial,status) values(?,?,?,?)",
            (now(), root, serial, "Running"),
        ).lastrowid
        scope = json.dumps(
            {
                "extensions": sorted(filters.extensions),
                "from_date": filters.start,
                "to_date": filters.end,
                "min_bytes": filters.minimum,
                "max_bytes": filters.maximum,
                "business": business,
            },
            default=str,
        )
        c.execute("insert into scan_settings values(?,?,?)", (sid, mode, scope))
        if phone:
            c.executemany(
                "insert into scan_roots values(?,?,?)",
                [(sid, path, access) for path, access in phone.access.items()],
            )
    status = "Interrupted"
    try:
        with (
            ThreadPoolExecutor(max_workers=max(1, min(workers, 16))) as pool,
            db() as c,
        ):
            queue = deque()
            it = iter(paths)
            total = 0
            for i in range(len(paths)):
                while len(queue) < 32 and (item := next(it, None)):
                    queue.append(pool.submit(analyze, item))
                control.check()
                row = queue.popleft().result()
                if row is not None:
                    total += row[4]
                    inserted = c.execute(
                        "insert into files values(NULL,?,?,?,?,?,?,?,?,?,?,?,?)",
                        row[:-1],
                    )
                    if row[-1] is not None:
                        c.execute(
                            "insert into reused values(?,?)",
                            (inserted.lastrowid, row[-1]),
                        )
                if i % 100 == 0:
                    c.commit()
                if progress:
                    progress(i + 1, len(paths), total)
        status = (
            "Complete with errors"
            if query(
                "select 1 from files where scan=? and status='Unreadable' limit 1", sid
            )
            else "Complete"
        )
        if phone and phone.access:
            if not any(v in ("accessible", "partial") for v in phone.access.values()):
                status = "No accessible roots"
            elif any(
                v in ("denied", "unavailable", "partial") for v in phone.access.values()
            ):
                status = "Complete with errors"
        return sid
    finally:
        with db() as c:
            c.execute("update scans set status=? where id=?", (status, sid))


def duplicates(rows: list[dict], similar=False) -> list[dict]:
    from collections import Counter

    key = "visual" if similar else "sha256"
    counts = Counter(r[key] for r in rows if r["size"])
    return sorted(
        [r for r in rows if r[key] and counts[r[key]] > 1], key=lambda r: r[key]
    )


def missing(old, new):
    """Older accessible content without a byte-identical newer counterpart."""
    present = {r["sha256"] for r in new}
    return [r for r in old if r["sha256"] and r["sha256"] not in present]
