"""Exclusive writes, sanitized paths and content-verified, restartable exports."""

import os
import re
import tempfile
from pathlib import Path, PurePosixPath

import pyzipper

from core.storage_scanner import Control, source, stream
from database.index import db, now, query


def safe(part: str) -> str:
    if part.lower() in {".statuses", ".thumbnails", ".nomedia"}:
        return part
    name = (
        re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", part).strip(" .")[:100].rstrip(" .")
        or "_"
    )
    if re.fullmatch(r"CON|PRN|AUX|NUL|COM\d|LPT\d", name.split(".")[0], re.IGNORECASE):
        name = "_" + name
    return name


def target(root: Path, rel: str) -> Path:
    parts = PurePosixPath(rel).parts
    if not parts or ".." in parts or parts[0] == "/":
        raise ValueError("Unsafe path")
    dest = root.joinpath(*(safe(p) for p in parts))
    if not dest.resolve().is_relative_to(root) or dest.is_symlink():
        raise ValueError("Unsafe destination")
    return dest


def outside(rows, output: Path):
    for sid in {r["scan"] for r in rows}:
        s = query("select * from scans where id=?", sid)[0]
        if not s["serial"] and output.is_relative_to(Path(s["root"])):
            raise ValueError("Choose a destination outside the source tree")


def verified(path, row, control):
    with path.open("rb") as f:
        return stream(f, control=control)[1] == row["sha256"]


def copy_one(row, dest, control):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if verified(dest, row, control):
            return "Already verified"
        raise FileExistsError("Destination conflict")
    with source(row, control) as p, p.open("rb") as src, dest.open("xb") as out:
        try:
            if stream(src, out, control)[1] != row["sha256"]:
                raise OSError("Source changed")
            out.close()
            if not verified(dest, row, control):
                raise OSError("Write verification failed")
            if row["modified"] is not None:
                os.utime(dest, (row["modified"], row["modified"]))
        except BaseException:
            out.close()
            dest.unlink(missing_ok=True)
            raise
    return "Verified"


def recover(
    rows: list[dict],
    output: Path,
    organize: bool = False,
    password: bytes | None = None,
    control: Control | None = None,
    progress=None,
) -> list[dict]:
    if not rows:
        raise ValueError("Select files first")
    output = output.resolve()
    outside(rows, output)
    control = control or Control()
    archive = output.suffix.lower() == ".zip"
    if password is not None and (not archive or not password):
        raise ValueError("Encryption requires a ZIP and nonempty passphrase")
    output.parent.mkdir(parents=True, exist_ok=True)
    results = []
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() if archive else output
        for i, row in enumerate(rows, 1):
            control.check()
            error = ""
            dest = root
            try:
                if not row["sha256"]:
                    raise OSError("Unreadable at scan")
                dest = target(
                    root,
                    row["kind"] + "/" + PurePosixPath(row["rel"]).name
                    if organize
                    else row["rel"],
                )
                status = copy_one(row, dest, control)
                total += row["size"]
            except InterruptedError:
                raise
            except Exception as exc:
                status = "Failed"
                error = type(exc).__name__
            destination = (
                str(output) + "!/" + dest.relative_to(root).as_posix()
                if archive
                else str(dest)
            )
            result = dict(
                row,
                created=now(),
                destination=destination,
                recovery=status,
                error=error,
            )
            results.append(result)
            if not archive:
                record([result])
            if progress:
                progress(i, len(rows), total)
        if archive:
            try:
                publish_zip(output, root, results, control, password)
            except BaseException as exc:
                for result in results:
                    result["recovery"] = "Failed"
                    result["error"] = (
                        result["error"] or "Archive aborted: " + type(exc).__name__
                    )
                record(results)
                raise
            record(results)
    return results


def record(results):
    with db() as c:
        c.executemany(
            "insert into history values(NULL,?,?,?,?,?)",
            [
                (r["created"], r["id"], r["destination"], r["recovery"], r["error"])
                for r in results
            ],
        )


def publish_zip(
    output: Path,
    root: Path,
    results: list[dict],
    control: Control,
    password: bytes | None,
) -> None:
    """Verify each archived member against its indexed content, including AES authentication."""
    if any(r["error"] for r in results):
        raise OSError("ZIP cancelled: one or more files failed verification")
    expected = {
        r["destination"].removeprefix(str(output) + "!/"): r["sha256"] for r in results
    }
    with output.open("xb") as f:
        try:
            with pyzipper.AESZipFile(f, "w", compression=pyzipper.ZIP_DEFLATED) as z:
                if password:
                    z.setpassword(password)
                    z.setencryption(pyzipper.WZ_AES, nbits=256)
                for name in expected:
                    control.check()
                    with (
                        (root / name).open("rb") as src,
                        z.open(name, "w", force_zip64=True) as dst,
                    ):
                        stream(src, dst, control)
            f.close()
            with pyzipper.AESZipFile(output) as z:
                if password:
                    z.setpassword(password)
                for name, sha in expected.items():
                    with z.open(name) as member:
                        if stream(member, control=control)[1] != sha:
                            raise OSError("ZIP verification failed")
        except BaseException:
            f.close()
            output.unlink(missing_ok=True)
            raise
