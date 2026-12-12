"""Per-user local index; do not store file contents or chat text."""

import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path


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
        CREATE INDEX IF NOT EXISTS by_scan ON files(scan);
        CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,created TEXT,file_id INTEGER,destination TEXT,status TEXT,error TEXT);""")
        yield conn


def query(sql: str, *params) -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute(sql, params)]


def files(scan: int = 0) -> list[dict]:
    return query(
        "select * from files where scan=coalesce(nullif(?,0),(select max(id) from scans)) order by id",
        scan,
    )


def history() -> list[dict]:
    return query(
        "select f.*,h.created,h.destination,h.status as recovery,h.error from history h join files f on f.id=h.file_id order by h.id desc"
    )
