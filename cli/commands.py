"""WA-RecoverX command line."""

import logging
import shutil
import sys
from collections import Counter
from pathlib import Path

import typer
from rich.console import Console
from rich.progress import Progress
from rich.table import Table
from rich.text import Text

from ai.ollama_client import ask, ocr, rank_messages
from ai.semantic_search import find
from cli.banner import banner
from core import adb_manager as adb
from core.archives import unpack
from core.chat_parser import old_messages, read_chat
from core.media_repair import repair as fix
from core.recovery_engine import recover as export
from core.scan_options import Filters
from core.storage_scanner import duplicates as grouped
from core.storage_scanner import inventory, missing, source
from database.index import files, history, home, query, roots, scan_report
from reports.writer import write

app = typer.Typer(
    no_args_is_help=True,
    pretty_exceptions_enable=False,
    help="WA-RecoverX • Authorized device recovery only",
)
console = Console()


def show(rows):
    table = Table(
        "ID",
        "Category",
        "Bytes",
        "Status",
        "Evidence",
        "Relative path",
        header_style="bold cyan",
    )
    for r in rows:
        table.add_row(
            str(r["id"]),
            r["kind"],
            str(r["size"]),
            r["status"],
            Text(r["classification"] + " " + r["flags"]),
            Text(r["rel"]),
        )
    console.print(table)
    console.print(f"{len(rows)} files • {sum(r['size'] for r in rows):,} bytes")


def choose(serial: str) -> str:
    if serial:
        return serial
    devices = adb.devices()
    ready = [s for s, v in devices.items() if v == "device"]
    if not ready:
        raise PermissionError(adb.HELP)
    if len(ready) == 1:
        return ready[0]
    console.print(ready)
    return typer.prompt("Select device serial")


def progress_call(label, func, *args, **kwargs):
    with Progress() as p:
        task = p.add_task(label, total=None)
        return func(
            *args,
            **kwargs,
            progress=lambda n, t, b: p.update(task, total=t, completed=n),
        )


@app.command()
def devices():
    console.print(adb.devices())
    console.print(adb.HELP)


@app.command()
def connect(address: str = "", pair: bool = False):
    if address:
        console.print(adb.connect(address, pair), markup=False)
    else:
        devices()


@app.command()
def device_info(serial: str = ""):
    console.print(adb.Phone(choose(serial)).info())


@app.command("roots")
def storage_roots(
    serial: str = "",
    business: bool = False,
    approve_root: list[str] = typer.Option(None, "--approve-root"),
):
    """Probe directories without listing files. Show mounted public volume IDs."""
    phone = adb.Phone(choose(serial), tuple(approve_root or ()), business)
    for path, state in phone.discover().items():
        console.print(Text(f"{state:12} {path}"))
    try:
        volumes = phone.volumes()
    except OSError:
        console.print("Public volume discovery unavailable")
    else:
        console.print("Public mounts (not automatically scanned):", volumes)


@app.command("scan-report")
def inventory_report(scan: int = 0, output: Path = Path("scan.html")):
    """Export scan evidence and root access results without copying any files."""
    console.print(write(scan_report(scan), output))


@app.command()
def scan(
    folder: Path | None = None,
    serial: str = "",
    quick: bool = False,
    incremental: bool = False,
    deep: bool = False,
    business: bool = False,
    media: bool = False,
    backups: bool = False,
    workers: int = typer.Option(3, min=1, max=16),
    approve_root: list[str] = typer.Option(
        None,
        "--approve-root",
        help="Explicit Android directory grant for this scan. Repeat for additional directories.",
    ),
    extensions: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    min_bytes: int | None = None,
    max_bytes: int | None = None,
    reconnect_seconds: int | None = None,
    config: Path | None = None,
):
    """Index an owned folder, mounted MTP path or authorized Android device."""
    modes = [
        name
        for name, enabled in [
            ("quick", quick),
            ("incremental", incremental),
            ("deep", deep),
            ("media", media),
            ("backups", backups),
        ]
        if enabled
    ]
    if len(modes) > 1 or (folder and (serial or business)):
        raise ValueError("Choose one source and one scan mode")
    filters = Filters.load(
        config,
        extensions=extensions,
        from_date=from_date,
        to_date=to_date,
        min_bytes=min_bytes,
        max_bytes=max_bytes,
        reconnect_seconds=reconnect_seconds,
    )
    if not folder:
        serial = choose(serial)
    sid = progress_call(
        "Indexing",
        inventory,
        folder,
        serial,
        business,
        next(iter(modes), "full"),
        workers,
        extra_roots=tuple(approve_root or ()),
        filters=filters,
    )
    rows = files(sid)
    status = query("select status from scans where id=?", sid)[0]["status"]
    console.print(f"Scan {sid}: {len(rows)} files • {status}")
    for root in roots(sid):
        console.print(Text(f"{root['access']:12} {root['path']}"))
    if status == "No accessible roots":
        raise PermissionError(adb.HELP)
    console.print(Counter(r["status"] for r in rows))
    console.print(Counter(r["kind"] for r in rows))


@app.command()
def scans():
    console.print(query("select * from scans order by id desc"))


@app.command()
def search(
    text: str = typer.Argument(""),
    scan: int = 0,
    kind: str = typer.Option("", "--type"),
    damaged: bool = False,
    evidence: str = "",
):
    show(
        [
            r
            for r in files(scan)
            if text.casefold() in r["rel"].casefold()
            and (not kind or kind == r["kind"])
            and evidence.casefold()
            in (r["classification"] + " " + r["flags"]).casefold()
            and (
                not damaged
                or r["status"] not in ("Existing", "Encrypted backup", "Exported chat")
            )
        ]
    )


@app.command()
def find_files(question: str, scan: int = 0):
    """Rule-based local search for types and dates (not content)."""
    show(find(files(scan), question))


@app.command()
def import_archive(
    path: Path, output: Path = typer.Option(...), encrypted: bool = False
):
    """Safely unpack an owned ZIP into a new folder and scan it."""
    secret = (
        typer.prompt("Archive passphrase", hide_input=True).encode()
        if encrypted
        else None
    )
    root = unpack(path, output, secret)
    console.print("Scan", progress_call("Indexing", inventory, root))


@app.command()
def recover(
    output: Path = Path("recovered"),
    scan: int = 0,
    all_files: bool = typer.Option(False, "--all"),
    kind: str = typer.Option("", "--type"),
    ids: str = "",
    organize: bool = False,
    encrypt: bool = False,
):
    """Recover comma-separated IDs or a category. A .zip suffix creates an archive."""
    if not any((ids, kind, all_files)):
        all_files = typer.confirm("Recover all indexed files?", abort=True)
    selected = {int(i) for i in ids.split(",") if i}
    rows = [
        r
        for r in files(scan)
        if (not kind or kind == r["kind"]) and (not selected or r["id"] in selected)
    ]
    if ids and (not selected or selected != {r["id"] for r in rows}):
        raise ValueError("Use valid IDs from the selected scan and category")
    password = (
        typer.prompt(
            "New archive passphrase", hide_input=True, confirmation_prompt=True
        ).encode()
        if encrypt
        else None
    )
    results = progress_call("Verifying", export, rows, output, organize, password)
    console.print(Counter(r["recovery"] for r in results))
    if any(r["error"] for r in results):
        raise OSError("Partial export. See recovery report for affected files.")


@app.command()
def backups(scan: int = 0):
    show([r for r in files(scan) if r["kind"] == "backups"])
    console.print(
        "Encrypted databases remain sealed. Use WhatsApp’s official Restore flow with the original account and backup credentials."
    )


@app.command()
def compare(
    old: int = typer.Option(...), new: int = typer.Option(...), backups: bool = False
):
    a, b = files(old), files(new)
    if not a or not b:
        raise ValueError("Both scans must have indexed files")
    show([r for r in missing(a, b) if not backups or r["kind"] == "backups"])


@app.command()
def duplicates(scan: int = 0, similar: bool = False):
    show(grouped(files(scan), similar))


@app.command()
def repair(
    file_id: int,
    output: Path = typer.Option(...),
    action: str = typer.Option("image", help="image, thumbnail, audio or remux"),
):
    rows = query("select * from files where id=?", file_id)
    if not rows:
        raise ValueError("Unknown file ID")
    with source(rows[0]) as p:
        console.print(fix(p, output, action))


@app.command()
def import_chat(
    path: Path,
    output: Path | None = None,
    newer: Path | None = None,
    sender: str = "",
    text: str = "",
):
    rows = read_chat(path)
    if newer:
        rows = old_messages(rows, read_chat(newer))
    rows = [
        r
        for r in rows
        if (not sender or sender == r["sender"])
        and text.casefold() in r["message"].casefold()
    ]
    console.print(Counter(r["sender"] for r in rows))
    if output:
        console.print(write(rows, output))
    else:
        console.print(rows)


@app.command()
def report(format: str = "html", output: Path | None = None):
    console.print(write(history(), output or Path("recovery." + format)))


@app.command()
def assistant(
    model: str = typer.Option(...),
    question: str = "Summarize the supplied records.",
    chat: Path | None = None,
    image: Path | None = None,
    semantic: bool = False,
):
    """Ask a trusted offline Ollama model about a chat, image or recovery history."""
    if chat and image or semantic and not chat:
        raise ValueError("Choose one source. Semantic ranking needs --chat.")
    if semantic:
        console.print(rank_messages(model, question, read_chat(chat)))
        return
    if chat:
        context = "\n".join(r["sender"] + ": " + r["message"] for r in read_chat(chat))
    elif image:
        context = ""
    else:
        context = "\n".join(
            r["rel"] + " " + r["recovery"] + " " + r["error"] for r in history()
        )
    if len(context) > 4500:
        console.print("Using first 4,500 characters only.")
    console.print(ask(model, question, context, image), markup=False)


@app.command()
def extract_text(image: Path):
    """Read an image locally using Tesseract."""
    console.print(ocr(image), markup=False)


@app.command()
def doctor():
    for cmd in ("adb", "ffmpeg", "ffprobe", "tesseract", "ollama"):
        console.print(cmd, shutil.which(cmd) or "not on PATH")
    try:
        import PySide6.QtWidgets as qt

        console.print("Qt ready", qt.__name__)
    except ImportError as e:
        console.print(str(e))


@app.command()
def purge():
    """Close all other instances first."""
    typer.confirm("Remove local index and history? Exported files remain.", abort=True)
    (home() / "index.sqlite").unlink(missing_ok=True)


@app.command()
def gui():
    from gui.main_window import launch

    launch()


def main():
    banner(console)
    try:
        app()
    except Exception as exc:
        logging.basicConfig(
            filename=home() / "errors.log", format="%(asctime)s %(message)s"
        )
        logging.error("%s", type(exc).__name__)
        console.print(f"{type(exc).__name__}: {exc}", markup=False, style="bold red")
        sys.exit(1)
