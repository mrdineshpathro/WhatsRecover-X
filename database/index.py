"""Per-user local index; do not store file contents or chat text."""

import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from core.classification import classify


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def home() -> Path:
    p = Path(os.environ.get("WA_RECOVERX_HOME", Path.home() / ".wa-recoverx"))
    p.mkdir(parents=True, mode=0o700, exist_ok=True)
    return p


@contextmanager
def db():
    with closing(sqlite3.connect(home() / "index.sqlite", timeout=30)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.executescript("""CREATE TABLE IF NOT EXISTS scans(id INTEGER PRIMARY KEY,created TEXT,root TEXT,serial TEXT,status TEXT);
        CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,scan INTEGER,path TEXT,rel TEXT,kind TEXT,size INTEGER,modified REAL,sha256 TEXT,md5 TEXT,mime TEXT,status TEXT,details TEXT,visual TEXT);
        CREATE TABLE IF NOT EXISTS scan_settings(scan INTEGER PRIMARY KEY,mode TEXT,filters TEXT);
        CREATE TABLE IF NOT EXISTS reused(file_id INTEGER PRIMARY KEY,from_scan INTEGER);
        CREATE TABLE IF NOT EXISTS scan_roots(scan INTEGER,path TEXT,access TEXT,PRIMARY KEY(scan,path));
        CREATE INDEX IF NOT EXISTS by_scan ON files(scan);
        CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,created TEXT,file_id INTEGER,destination TEXT,status TEXT,error TEXT);""")
        yield conn


def query(sql: str, *params) -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute(sql, params)]


def files(scan: int = 0) -> list[dict]:
    return classify(
        query(
            "select f.*,r.from_scan from files f left join reused r on r.file_id=f.id where f.scan=coalesce(nullif(?,0),(select max(id) from scans)) order by f.id",
            scan,
        )
    )


def history() -> list[dict]:
    return query(
        "select f.*,h.created,h.destination,h.status as recovery,h.error from history h join files f on f.id=h.file_id order by h.id desc"
    )


def roots(scan: int) -> list[dict]:
    return query("select path,access from scan_roots where scan=? order by path", scan)


def scan_report(scan: int = 0) -> list[dict]:
    """Include root diagnostics even when no file could be read."""
    info = query(
        "select * from scans where id=coalesce(nullif(?,0),(select max(id) from scans))",
        scan,
    )
    if not info:
        raise ValueError("No matching scan")
    meta = info[0]
    sid = meta["id"]
    settings = query("select mode,filters from scan_settings where scan=?", sid)
    scope = settings[0] if settings else {"mode": "unknown", "filters": ""}
    rows = files(sid)
    columns = (
        "id",
        "scan",
        "path",
        "rel",
        "kind",
        "size",
        "modified",
        "sha256",
        "md5",
        "mime",
        "status",
        "details",
        "visual",
        "from_scan",
        "backup_version",
        "backup_date",
        "classification",
        "flags",
    )
    output = []
    for r in rows:
        output.append(
            dict(
                r,
                record="file",
                created=meta["created"],
                scan_status=meta["status"],
                **scope,
            )
        )
    for root in roots(sid) or [{"path": meta["root"], "access": meta["status"]}]:
        item = dict.fromkeys(columns, "")
        item.update(
            scan=sid,
            path=root["path"],
            status=root["access"],
            record="root",
            created=meta["created"],
            scan_status=meta["status"],
            **scope,
        )
        output.append(item)
    return output
