"""Import ordinary or AES ZIP backups into a fresh local folder, never in place."""

import shutil
from pathlib import Path, PurePosixPath

import pyzipper

from core.recovery_engine import target
from core.storage_scanner import stream


def unpack(
    path: Path,
    destination: Path,
    password: bytes | None = None,
    limit: int = 16 * 1024**3,
) -> Path:
    root = destination.absolute()
    with pyzipper.AESZipFile(path) as archive:
        if password:
            archive.setpassword(password)
        entries = archive.infolist()
        if len(entries) > 100000 or sum(i.file_size for i in entries) > limit:
            raise ValueError("Archive exceeds configured limits")
        for item in entries:
            name = item.filename.replace("\\", "/")
            if (
                ":" in name
                or ".." in PurePosixPath(name).parts
                or name.startswith("/")
                or (item.external_attr >> 16) & 0o170000 == 0o120000
            ):
                raise ValueError("Unsafe archive member")
            if item.file_size > max(1, item.compress_size) * 1000:
                raise ValueError("Excessive compression ratio")
        root.mkdir(mode=0o700)
        try:
            for item in entries:
                if item.is_dir():
                    continue
                out = target(root.resolve(), item.filename.replace("\\", "/"))
                out.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as src, out.open("xb") as dest:
                    if stream(src, dest)[0] != item.file_size:
                        raise OSError("Archive size mismatch")
        except BaseException:
            shutil.rmtree(root)
            raise
    return root
