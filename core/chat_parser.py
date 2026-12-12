"""Parse common numeric Android/iOS chat exports without extracting ZIP entries."""

import re
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

LIMIT = 32 * 1024 * 1024
HEADER = re.compile(
    r"^\[?(\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}),?\s+(\d{1,2}:\d\d(?::\d\d)?(?:\s?[aApP]\.?[mM]\.?)?)\]?\s+(?:- )?(.*)$"
)


def read_chat(path: Path) -> list[dict]:
    names = set()
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            texts = []
            for info in z.infolist():
                p = PurePosixPath(info.filename.replace("\\", "/"))
                if (
                    p.is_absolute()
                    or ".." in p.parts
                    or ":" in str(p)
                    or (info.external_attr >> 16) & 0o170000 == 0o120000
                ):
                    raise ValueError("Unsafe archive entry")
                if info.is_dir():
                    continue
                names.add(p.name)
                if p.suffix.lower() == ".txt":
                    texts.append(info)
            if len(texts) != 1 or texts[0].file_size > LIMIT:
                raise ValueError("Expected one chat TXT up to 32 MiB")
            with z.open(texts[0]) as f:
                data = f.read(LIMIT + 1)
    else:
        with path.open("rb") as f:
            data = f.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Chat exceeds 32 MiB")
    rows = []
    for line in (
        data.decode("utf-8-sig")
        .replace("\u200e", "")
        .replace("\u200f", "")
        .splitlines()
    ):
        if match := HEADER.match(line):
            date, time, body = match.groups()
            sender, sep, msg = body.partition(": ")
            if not sep:
                sender, msg = "", body
            attachment = (
                re.sub(r"\s*\(file attached\)$", "", msg)
                .removeprefix("<attached: ")
                .removesuffix(">")
            )
            rows.append(
                dict(
                    date=date,
                    time=time,
                    sender=sender,
                    message=msg,
                    attachment=attachment if attachment in names else "",
                )
            )
        elif rows:
            rows[-1]["message"] += "\n" + line
    if not rows:
        raise ValueError("No recognized message headers")
    return rows


def old_messages(old, new):
    def key(r):
        return tuple(r[k] for k in ("date", "time", "sender", "message"))

    remaining = Counter(map(key, new))
    out = []
    for r in old:
        if remaining[key(r)]:
            remaining[key(r)] -= 1
        else:
            out.append(r)
    return out
