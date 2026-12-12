"""Non-destructive repair attempts; only publish validated derivatives."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps


def repair(src: Path, out: Path, action: str) -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        suffix = {
            "thumbnail": ".jpg",
            "image": ".png",
            "audio": ".wav",
            "remux": ".mp4",
        }[action]
        if out.suffix.lower() != suffix:
            raise ValueError("Output must end in " + suffix)
        fixed = Path(tmp) / ("result" + suffix)
        if action in ("thumbnail", "image"):
            with Image.open(src) as im:
                if im.width * im.height > 40000000:
                    raise ValueError("Image too large")
                image = ImageOps.exif_transpose(im).convert(
                    "RGB" if action == "thumbnail" else "RGBA"
                )
                if action == "thumbnail":
                    image.thumbnail((512, 512))
                image.info.clear()
                image.save(fixed)
            with Image.open(fixed) as im:
                im.load()
        else:
            flags = (
                ["-vn", "-c:a", "pcm_s16le"]
                if action == "audio"
                else ["-c", "copy", "-movflags", "+faststart"]
            )
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file",
                    "-format_whitelist",
                    "mov,matroska,webm,ogg,mp3,wav,aac,flac,avi",
                    "-i",
                    str(src.resolve()),
                    "-map_metadata",
                    "-1",
                    *flags,
                    str(fixed),
                ],
                timeout=600,
                check=True,
            )
            subprocess.run(
                ["ffprobe", "-v", "error", str(fixed)], timeout=30, check=True
            )
        with fixed.open("rb") as source, out.open("xb") as dest:
            try:
                shutil.copyfileobj(source, dest)
            except BaseException:
                dest.close()
                out.unlink(missing_ok=True)
                raise
    return out
