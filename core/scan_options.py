"""Scan constraints. Configuration files cannot grant storage access."""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath


@dataclass(frozen=True)
class Filters:
    extensions: frozenset[str] = frozenset()
    start: date | None = None
    end: date | None = None
    minimum: int = 0
    maximum: int | None = None
    reconnect: int = 10

    @classmethod
    def load(cls, config: Path | None = None, **overrides) -> "Filters":
        data = json.loads(config.read_text(encoding="utf8")) if config else {}
        if not isinstance(data, dict) or data.keys() - {
            "extensions",
            "from_date",
            "to_date",
            "min_bytes",
            "max_bytes",
            "reconnect_seconds",
        }:
            raise ValueError("Unknown scan settings; roots require explicit approval")
        data.update({k: v for k, v in overrides.items() if v is not None})
        for key in ("extensions", "from_date", "to_date"):
            if key in data and not isinstance(data[key], str):
                raise ValueError(f"{key} must be a string")
        extensions = frozenset(
            e.strip().lower().lstrip(".")
            for e in data.get("extensions", "").split(",")
            if e.strip()
        )
        start = date.fromisoformat(data["from_date"]) if data.get("from_date") else None
        end = date.fromisoformat(data["to_date"]) if data.get("to_date") else None
        low = data.get("min_bytes", 0)
        high = data.get("max_bytes")
        retry = data.get("reconnect_seconds", 10)
        if (
            type(low) is not int
            or low < 0
            or (high is not None and (type(high) is not int or high < low))
        ):
            raise ValueError("Invalid byte range")
        if start and end and start > end:
            raise ValueError("Invalid modification date range")
        if type(retry) is not int or not 0 <= retry <= 120:
            raise ValueError("Reconnect window must be 0–120 seconds")
        return cls(extensions, start, end, low, high, retry)

    def matches_name(self, path: str) -> bool:
        return (
            not self.extensions
            or PurePosixPath(path).suffix[1:].lower() in self.extensions
        )

    @property
    def needs_stat(self) -> bool:
        return bool(self.start or self.end or self.minimum or self.maximum is not None)

    def matches_stat(self, size: int, modified: float) -> bool:
        if size < self.minimum or self.maximum is not None and size > self.maximum:
            return False
        if self.start or self.end:
            day = date.fromtimestamp(modified)
            if self.start and day < self.start or self.end and day > self.end:
                return False
        return True
