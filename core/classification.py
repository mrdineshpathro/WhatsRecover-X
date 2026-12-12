"""Derive non-exclusive labels from path, content evidence and scan-local hashes."""

import re
from collections import Counter
from datetime import date
from pathlib import PurePosixPath

from core.file_validator import MEDIA


def classify(rows: list[dict]) -> list[dict]:
    counts = Counter(r["sha256"] for r in rows if r["sha256"] and r["size"])
    for row in rows:
        path = PurePosixPath(row["rel"].lower())
        parts = set(path.parts[:-1])
        flags = []
        labels = []
        if row.get("from_scan"):
            flags.append("Cached")
        if any(part.startswith(".") for part in path.parts):
            flags.append("Hidden")
        for folder, label in [
            ("sent", "Sent"),
            ("private", "Private"),
            (".statuses", "Status"),
            ("statuses", "Status"),
        ]:
            if folder in parts:
                flags.append(label)
        if row["kind"] == "thumbnails":
            flags.append("Thumbnail")
        if "com.whatsapp.w4b" in parts or "whatsapp business" in parts:
            flags.append("Business")
        if "android" not in parts and parts.intersection(
            {"whatsapp", "whatsapp business"}
        ):
            flags.append("Legacy")
        if row["rel"].startswith("storage/"):
            flags.append("Removable")
        crypt = re.fullmatch(r"\.crypt(\d*)", path.suffix)
        row["backup_version"] = path.suffix[1:] if crypt else ""
        row["backup_date"] = ""
        if row["kind"] == "backups":
            match = re.search(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)", path.name)
            if match:
                try:
                    row["backup_date"] = date.fromisoformat(match[1]).isoformat()
                except ValueError:
                    pass
        if not row["sha256"]:
            labels.append("Inaccessible files")
        else:
            if row["status"] == "Empty":
                labels.append("Empty files")
            if row["status"].startswith("Corrupt"):
                labels.append("Corrupted files (suspected)")
            if row["status"] == "Exported chat":
                labels.append("Exported conversations")
            elif crypt:
                labels.append("Encrypted backups")
            elif row["kind"] == "backups":
                labels.append("Existing backups")
            elif row["kind"] in MEDIA:
                labels.append("Existing media")
            else:
                labels.append("Existing files")
            if counts[row["sha256"]] > 1:
                labels.append("Duplicate files")
                if row["kind"] in MEDIA:
                    labels.append("Surviving media copies")
        row["classification"] = "; ".join(labels)
        row["flags"] = "; ".join(flags)
    return rows
