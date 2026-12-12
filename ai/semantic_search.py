"""Deterministic offline query shortcuts. No model or remote inference required."""

import re
from datetime import date, datetime, timedelta


def find(rows: list[dict], query: str, today: date | None = None) -> list[dict]:
    today = today or date.today()
    start = end = None
    q = query.casefold().strip()
    if "last month" in q:
        end = today.replace(day=1)
        start = (end - timedelta(days=1)).replace(day=1)
    elif "yesterday" in q:
        start, end = today - timedelta(days=1), today
    elif "today" in q:
        start, end = today, today + timedelta(days=1)
    categories = {
        "voice notes": "voice",
        "voice messages": "voice",
        "images": "images",
        "videos": "videos",
        "documents": "documents",
        "backups": "backups",
        "audio": "audio",
        "stickers": "stickers",
    }
    category = next((v for k, v in categories.items() if k in q), None)
    pdf = bool(re.search(r"\bpdfs?\b", q))
    screen = "screenshot" in q
    if not any([start, category, pdf, screen]):
        raise ValueError(
            "Use images, videos, voice notes, documents, PDF, screenshots, today, yesterday or last month"
        )
    result = []
    for r in rows:
        name = r["rel"].casefold()
        if category and r["kind"] != category:
            continue
        if pdf and not name.endswith(".pdf"):
            continue
        if screen and not re.search("screen[ _-]?shot", name):
            continue
        if start and (
            not r["modified"]
            or not start <= datetime.fromtimestamp(r["modified"]).date() < end
        ):
            continue
        result.append(r)
    return result
