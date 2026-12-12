"""Bounded parallel inventory with cancellable streaming and verified previews."""

import hashlib
import os
import tempfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from threading import Event

from core.adb_manager import Phone
from core.file_validator import MEDIA, inspect, kind
from database.index import db, files, home, now, query


class Control:
    def __init__(self):
        self.gate = Event()
        self.gate.set()
        self.cancelled = False

    def check(self):
        self.gate.wait()
        if self.cancelled:
            raise InterruptedError("Cancelled")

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
            with phone.open(path) as (src, expected, modified), p.open("xb") as out:
                if stream(src, out, control)[0] != expected:
                    raise OSError("Interrupted phone transfer")
            os.utime(p, (modified, modified))
            yield p


@contextmanager
def source(row: dict, control: Control | None = None):
    scan = query("select * from scans where id=?", row["scan"])[0]
    if not scan["serial"] and not Path(row["path"]).resolve().is_relative_to(
        Path(scan["root"])
    ):
        raise ValueError("Path left scan root")
    with local(
        row["path"], Phone(scan["serial"]) if scan["serial"] else None, control
    ) as path:
        yield path


def inventory(
    folder: Path | None = None,
    serial: str = "",
    business: bool = False,
    mode: str = "full",
    workers: int = 3,
    progress=None,
    control: Control | None = None,
) -> int:
    """A scan never writes into a source folder. Missing roots are not empty recoveries."""
    control = control or Control()
    if bool(folder) == bool(serial):
        raise ValueError("Choose one folder or authorized serial")
    phone = Phone(serial) if serial else None
    root = str(folder.resolve(strict=True)) if folder else "/sdcard"
    if folder and not Path(root).is_dir():
        raise NotADirectoryError(root)

    previous = {}
    if mode == "incremental":
        if phone:
            raise ValueError("Incremental indexing requires a local folder")
        prior = query(
            "select id from scans where root=? and status='Complete' order by id desc limit 1",
            root,
        )
        if prior:
            previous = {r["path"]: r for r in files(prior[0]["id"]) if r["sha256"]}
    if folder and home().resolve().is_relative_to(Path(root)):
        raise ValueError("Scan a narrower folder outside the application index")

    def walk():
        if phone:
            yield from phone.paths(business)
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
        k = kind(path if phone else Path(path).relative_to(root).as_posix())
        if (
            (mode == "quick" and k == "other")
            or (mode == "media" and k not in MEDIA)
            or (mode == "backups" and k != "backups")
        ):
            continue
        paths.append(path)
    if phone and not paths:
        raise OSError(
            "No matching accessible files. Check shared storage or use a mounted folder."
        )

    def analyze(path):
        control.check()
        rel = (
            str(PurePosixPath(path).relative_to(root))
            if phone
            else Path(path).relative_to(root).as_posix()
        )
        k = kind(rel)
        base = (sid, path, rel, k)
        try:
            with local(path, phone, control) as p:
                st = p.stat()
                cached = previous.get(path)
                if (
                    cached
                    and cached["size"] == st.st_size
                    and cached["modified"] == st.st_mtime
                ):
                    return (
                        *base,
                        *(
                            cached[key]
                            for key in (
                                "size",
                                "modified",
                                "sha256",
                                "md5",
                                "mime",
                                "status",
                                "details",
                                "visual",
                            )
                        ),
                    )
                with p.open("rb") as src:
                    size, sha, md5 = stream(src, control=control)
                meta = inspect(p, k, mode == "deep")
                if p.stat().st_mtime_ns != st.st_mtime_ns or st.st_size != size:
                    raise OSError("Changed during scan")
                return (*base, size, st.st_mtime, sha, md5, *meta)
        except InterruptedError:
            raise
        except Exception as exc:
            return (*base, 0, None, "", "", "", "Unreadable", type(exc).__name__, "")

    with db() as c:
        sid = c.execute(
            "insert into scans(created,root,serial,status) values(?,?,?,?)",
            (now(), root, serial, "Running"),
        ).lastrowid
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
                row = queue.popleft().result()
                total += row[4]
                c.execute("insert into files values(NULL,?,?,?,?,?,?,?,?,?,?,?,?)", row)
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
