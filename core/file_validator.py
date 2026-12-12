"""Content signatures and bounded media inspection, not proof of playability."""

import json
import mimetypes
import re
import shutil
import subprocess
from pathlib import Path

import filetype
from PIL import ExifTags, Image

TYPES = {
    "images": "jpg jpeg png heic webp bmp tif tiff avif",
    "videos": "mp4 mov mkv avi webm 3gp",
    "audio": "mp3 m4a aac ogg flac wav",
    "voice": "opus",
    "documents": "pdf txt csv doc docx xls xlsx ppt pptx rtf json",
    "animations": "gif",
    "backups": "zip tar gz rar 7z db sqlite",
}
MEDIA = set(TYPES) - {"backups", "documents"} | {"stickers", "thumbnails"}


def kind(path: str) -> str:
    p = Path(path.lower())
    ext = p.suffix[1:]
    if re.fullmatch(r"crypt\d*", ext):
        return "backups"
    for word, category in [
        ("thumbnail", "thumbnails"),
        ("sticker", "stickers"),
        ("voice notes", "voice"),
    ]:
        if word in str(p):
            return category
    return next((k for k, v in TYPES.items() if ext in v.split()), "other")


def inspect(path: Path, category: str, deep: bool) -> tuple:
    if not path.stat().st_size:
        return "", "Empty", "", ""
    with path.open("rb") as f:
        sig = filetype.guess(f.read(8192))
    ext = path.suffix.lower()
    inferred = mimetypes.guess_type(str(path))[0]
    mime = sig.mime if sig else inferred or "application/octet-stream"
    status = "Existing"
    details = {}
    visual = ""
    if re.fullmatch(r"\.crypt\d*", ext):
        return mime, "Encrypted backup", ext, ""
    if (
        sig
        and inferred
        and inferred != mime
        and ext not in {".docx", ".xlsx", ".pptx", ".opus", ".m4a", ".ogg"}
    ):
        status = "Signature mismatch"
    if ext == ".pdf" and not sig:
        status = "Suspect PDF header"
    if category in {"images", "stickers", "animations", "thumbnails"} and ext not in {
        ".heic",
        ".avif",
    }:
        try:
            with Image.open(path) as image:
                details = {"width": image.width, "height": image.height}
                if deep:
                    if image.width * image.height > 40000000:
                        return mime, "Large image not decoded", json.dumps(details), ""
                    details.update(
                        {
                            ExifTags.TAGS[k]: str(v)[:128]
                            for k, v in image.getexif().items()
                            if k in (271, 272, 306, 274)
                        }
                    )
                    image.load()
                    pixels = list(image.resize((8, 8)).convert("L").tobytes())
                    mean = sum(pixels) / 64
                    visual = "".join("1" if p > mean else "0" for p in pixels)
                else:
                    image.verify()
        except Exception:
            status = "Corrupt or unsupported image"
    elif deep and category in {"videos", "audio", "voice"} and shutil.which("ffprobe"):
        p = subprocess.run(
            [
                "ffprobe",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "mov,matroska,webm,ogg,mp3,wav,aac,flac,avi",
                "-v",
                "error",
                "-show_entries",
                "format=duration,format_name:stream=codec_name,width,height",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            timeout=45,
        )
        if p.returncode:
            status = "Corrupt or unsupported media"
        else:
            details = json.loads(p.stdout)
    return mime, status, json.dumps(details), visual
