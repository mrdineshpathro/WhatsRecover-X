"""Desktop workspace: background operations, live device status and selectable results."""

import os
import shutil
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import psutil
from PySide6 import QtCore as C
from PySide6 import QtGui as G
from PySide6 import QtWidgets as W

from ai.ollama_client import ask, ocr
from core import adb_manager as adb
from core.media_repair import repair
from core.recovery_engine import recover
from core.scan_options import Filters
from core.storage_scanner import Control, duplicates, inventory, source
from database.index import files, history, query, roots, scan_report
from gui.gallery import Files, Preview, prepare, thumbnail
from reports.writer import FORMATS, write


class Job(C.QThread):
    progress = C.Signal(int, int, float)
    done = C.Signal(object)
    error = C.Signal(str)

    def __init__(self, fn, parent):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            result = self.fn(self.progress.emit)
        except Exception as e:
            self.error.emit(str(e) or type(e).__name__)
        else:
            self.done.emit(result)


def button(box, name, fn, primary=False):
    b = W.QPushButton(name)
    b.clicked.connect(lambda: fn())
    b.setCursor(C.Qt.PointingHandCursor)
    box.addWidget(b)
    if primary:
        b.setObjectName("primary")
    return b


def line(box):
    layout = W.QHBoxLayout()
    box.addLayout(layout)
    return layout


def combo(box, items):
    c = W.QComboBox()
    c.addItems(items)
    box.addWidget(c)
    return c


def field(box, hint):
    e = W.QLineEdit()
    e.setPlaceholderText(hint)
    box.addWidget(e)
    return e


class Window(W.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WA-RecoverX   /   Offline workspace")
        self.resize(1250, 790)
        self.jobs = set()
        self.rows = []
        self.busy = False
        self.polling = False
        self.loading = False
        self.control = Control()
        self.settings = C.QSettings("WA-RecoverX", "Desktop")
        widget = W.QWidget()
        self.setCentralWidget(widget)
        layout = W.QHBoxLayout(widget)
        layout.setContentsMargins(16, 16, 20, 16)
        rail = W.QVBoxLayout()
        layout.addLayout(rail)
        logo = W.QLabel("  ◈   WA-RecoverX")
        logo.setObjectName("logo")
        rail.addWidget(logo)
        self.nav = W.QListWidget()
        self.nav.setFixedWidth(196)
        rail.addWidget(self.nav)
        self.nav.addItems(
            [
                "Overview",
                "Devices & access",
                "New scan",
                "Recovery results",
                "Image gallery",
                "Backups",
                "Duplicates",
                "Repair center",
                "Local assistant",
                "History & reports",
                "Settings & help",
            ]
        )
        self.health = W.QLabel()
        rail.addWidget(self.health)
        content = W.QVBoxLayout()
        layout.addLayout(content, 1)
        header = line(content)
        self.title = W.QLabel()
        self.title.setObjectName("title")
        header.addWidget(self.title)
        header.addStretch()
        self.connection = W.QLabel()
        header.addWidget(self.connection)
        self.stack = W.QStackedWidget()
        content.addWidget(self.stack, 1)

        def page():
            w = W.QWidget()
            self.stack.addWidget(w)
            v = W.QVBoxLayout(w)
            v.setSpacing(16)
            return v

        dash = page()
        intro = W.QLabel(
            "Welcome back"
            if query("select id from scans limit 1")
            else "Welcome • Start with your own phone or backup folder"
        )
        dash.addWidget(intro)
        self.stats = W.QGridLayout()
        dash.addLayout(self.stats)
        self.cards = []
        for i in range(15):
            card = W.QLabel()
            card.setObjectName("card")
            card.setAlignment(C.Qt.AlignCenter)
            self.stats.addWidget(card, i // 3, i % 3)
            self.cards.append(card)
        button(dash, "Configure a scan   →", lambda: self.nav.setCurrentRow(2), True)
        devices = page()
        tip = W.QLabel(
            adb.HELP
            + "\nOnly use your own device or files you are authorized to access. Disable debugging after use."
        )
        tip.setWordWrap(True)
        devices.addWidget(tip)
        self.phones = combo(devices, [])
        button(devices, "Read device information", self.info)
        self.infoText = W.QPlainTextEdit()
        self.infoText.setReadOnly(True)
        devices.addWidget(self.infoText)
        scan = page()
        scan.addWidget(
            W.QLabel(
                "SOURCE   /   Select a local backup, mounted storage or authorized phone"
            )
        )
        sources = line(scan)
        self.folder = field(
            sources, "Leave blank to use device selected under Devices & access"
        )
        button(sources, "Browse…", self.browse)
        self.mode = combo(
            scan, ["Full", "Quick", "Incremental", "Deep", "Media", "Backups"]
        )
        self.business = W.QCheckBox("Business only (ADB)")
        scan.addWidget(self.business)
        self.grants = W.QPlainTextEdit()
        self.grants.setMaximumHeight(72)
        self.grants.setPlaceholderText(
            "Additional approved Android directories • one per line, e.g. /storage/1234-ABCD/WhatsApp or /sdcard/Download/Chats"
        )
        scan.addWidget(self.grants)
        button(scan, "Check device roots & SD volumes", self.probe)
        ranges = line(scan)
        self.extensions = field(ranges, "Extensions: jpg,png")
        self.since = field(ranges, "From YYYY-MM-DD")
        self.until = field(ranges, "Through YYYY-MM-DD")
        sizes = line(scan)
        self.low = field(sizes, "Minimum bytes")
        self.high = field(sizes, "Maximum bytes")
        notice = W.QLabel(
            "Files are read and hashed locally. Phone scans temporarily copy each file for inspection. The index retains paths and metadata, not media contents."
        )
        notice.setWordWrap(True)
        scan.addWidget(notice)
        self.consent = W.QCheckBox("I am authorized to read this source")
        self.phones.activated.connect(lambda _: self.consent.setChecked(False))
        self.grants.textChanged.connect(lambda: self.consent.setChecked(False))
        self.folder.textChanged.connect(lambda: self.consent.setChecked(False))
        self.business.toggled.connect(lambda _: self.consent.setChecked(False))
        scan.addWidget(self.consent)
        button(scan, "Start scan", self.scan, True)
        scan.addStretch()
        results = page()
        row = line(results)
        self.scans = combo(row, [])
        self.scans.currentIndexChanged.connect(self.load)
        button(row, "Root access", self.access_log)
        button(row, "Scan report…", self.save_scan)
        self.count = W.QLabel()
        row.addWidget(self.count)
        row = line(results)
        self.search = field(row, "Paths or evidence")
        self.kind = combo(row, ["All types"])
        self.after = field(row, "From YYYY-MM-DD")
        self.minimum = field(row, "Min bytes")
        for e in [self.search, self.after, self.minimum]:
            e.textChanged.connect(self.filter)
        self.kind.currentIndexChanged.connect(self.filter)
        self.table = W.QTableView()
        results.addWidget(self.table)
        self.model = Files()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, W.QHeaderView.Stretch)
        self.table.setSortingEnabled(True)
        self.table.doubleClicked.connect(self.preview)
        row = line(results)
        button(row, "All", self.table.selectAll)
        button(row, "Clear", self.table.clearSelection)
        button(row, "Preview", self.preview)
        button(row, "Recover selection…", self.export, True)
        button(row, "ZIP…", lambda: self.export(True))
        self.note = W.QLabel()
        self.note.setWordWrap(True)
        results.addWidget(self.note)
        repairpage = page()
        repairpage.addWidget(
            W.QLabel(
                "Select one result first. Derivatives are always written to a new file."
            )
        )
        self.action = combo(repairpage, ["image", "thumbnail", "remux", "audio"])
        button(repairpage, "Save derivative…", self.fix, True)
        repairpage.addStretch()
        ai = page()
        ai.addWidget(
            W.QLabel(
                "Use a trusted offline Ollama daemon only. Sends up to 4,500 characters locally."
            )
        )
        self.modelname = field(ai, "Installed local model")
        self.question = field(ai, "Ask about selected file names or OCR text")
        button(ai, "OCR selected image with Tesseract", self.ocr)
        button(ai, "Ask about current selection / OCR", self.ask)
        self.answer = W.QPlainTextEdit()
        ai.addWidget(self.answer)
        hist = page()
        self.log = W.QPlainTextEdit()
        self.log.setReadOnly(True)
        hist.addWidget(self.log)
        self.format = combo(hist, FORMATS)
        button(hist, "Save recovery report…", self.report, True)
        settings = page()
        self.light = W.QCheckBox("Light theme")
        self.light.setChecked(self.settings.value("light", False, type=bool))
        self.light.toggled.connect(self.theme)
        settings.addWidget(self.light)
        settings.addWidget(W.QLabel("Parallel scan workers"))
        self.workers = W.QSpinBox()
        self.workers.setRange(1, 16)
        self.workers.setValue(3)
        settings.addWidget(self.workers)
        helptext = W.QLabel(
            "Use New scan to index an authorized source. Double-click a result to preview it. Ctrl/Shift selects multiple rows. Use Deep for image similarity metadata and FFprobe.\n\nOnly surviving files can be copied. Android scoped storage, flash trimming and encryption limit access. Use the official WhatsApp Restore flow for encrypted backups. No keys are requested.\n\nUse wa-recoverx doctor for dependency checks and wa-recoverx purge to clear the index after closing this window."
        )
        helptext.setWordWrap(True)
        settings.addWidget(helptext)
        settings.addStretch()
        self.status = W.QLabel("Ready")
        self.status.setTextFormat(C.Qt.PlainText)
        content.addWidget(self.status)
        row = line(content)
        self.bar = W.QProgressBar()
        row.addWidget(self.bar)
        self.pause = button(row, "Pause", self.toggle)
        self.cancel = button(row, "Cancel", lambda: self.control.stop())
        self.nav.currentRowChanged.connect(self.navigate)
        self.nav.setCurrentRow(0)
        self.theme()
        self.refresh()
        self.finished()
        self.tick()
        self.timer = C.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(4000)
        self.cachetimer = C.QTimer(self)
        self.cachetimer.timeout.connect(self.cache)
        self.cachetimer.start(120)

    def theme(self):
        light = self.light.isChecked()
        self.settings.setValue("light", light)
        bg, panel, ink, edge, accent = (
            ("#f3f6fb", "#ffffff", "#10253b", "#cad7e5", "#067458")
            if light
            else ("#070b12", "#101b2c", "#e0ecfc", "#233651", "#45ebb1")
        )
        self.setStyleSheet(
            f"""QWidget{{background:{bg};color:{ink};font:10pt "Segoe UI",sans-serif}} #title{{font-size:25px;font-weight:700;padding:12px}} #logo{{color:{accent};font-size:17px;font-weight:700;padding:15px 0}} QListWidget,QTableView,QPlainTextEdit,QLineEdit,QComboBox,QSpinBox,#card,QPushButton{{background:{panel};border:1px solid {edge};border-radius:8px;padding:9px}} QListWidget::item{{padding:12px 6px;border-radius:6px}} QListWidget::item:selected,QTableView::item:selected{{background:#164779;color:white}} QPushButton:hover{{border-color:#339aff}} #primary,QProgressBar::chunk{{background:#49e6ab;color:#03251c;font-weight:700}} QHeaderView::section{{background:{panel};padding:6px;border:none}} QProgressBar{{border:1px solid {edge};text-align:center}}"""
        )

    def job(self, fn, done, foreground=True, fail=None, controllable=False):
        if foreground:
            if self.busy:
                return self.status.setText("Wait for current operation")
            self.busy = True
            self.control = Control()
            self.start = time.monotonic()
            self.bar.setRange(0, 0)
            self.status.setText("Working…")
            self.pause.setEnabled(controllable)
            self.cancel.setEnabled(controllable)
        job = Job(fn, self)
        self.jobs.add(job)

        def success(value):
            if foreground:
                self.finished()
                self.status.setText("Complete")
            try:
                done(value)
            except Exception as e:
                self.status.setText(str(e))

        def error(msg):
            if foreground:
                self.finished()
                self.status.setText(msg)
            if fail:
                fail(msg)

        job.progress.connect(self.progress)
        job.done.connect(success, C.Qt.QueuedConnection)
        job.error.connect(error, C.Qt.QueuedConnection)
        job.finished.connect(lambda: self.release(job), C.Qt.QueuedConnection)
        job.start()

    def release(self, job):
        self.jobs.discard(job)
        job.deleteLater()

    def finished(self):
        self.busy = False
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.pause.setEnabled(False)
        self.cancel.setEnabled(False)
        self.pause.setText("Pause")

    def toggle(self):
        if self.control.gate.is_set():
            self.control.pause()
            self.pause.setText("Resume")
        else:
            self.control.resume()
            self.pause.setText("Pause")

    @C.Slot(int, int, float)
    def progress(self, n, t, b):
        elapsed = max(0.001, time.monotonic() - self.start)
        self.bar.setRange(0, t)
        self.bar.setValue(n)
        self.status.setText(
            f"{n:,} / {t:,} files    •    {b / 1048576 / elapsed:.1f} MiB/s    •    ~{elapsed * (t - n) / n:.0f}s left"
        )

    def tick(self):
        self.health.setText(
            f"CPU {psutil.cpu_percent()}%    RAM {psutil.virtual_memory().percent}%"
        )
        if self.polling:
            return
        if not shutil.which("adb"):
            self.connection.setText("Folder mode  /  ADB not installed")
            return
        self.polling = True

        def update(data):
            self.polling = False
            selected = self.phones.currentData()
            self.phones.clear()
            for serial, state in data.items():
                self.phones.addItem(serial + "   •   " + state, serial)
            if selected in data:
                self.phones.setCurrentIndex(self.phones.findData(selected))
            if selected != self.phones.currentData() and not self.folder.text():
                self.consent.setChecked(False)
            self.connection.setText(
                f"{list(data.values()).count('device')} authorized   /   {len(data)} connected"
            )

        self.job(lambda _: adb.devices(), update, False, lambda _: update({}))

    def info(self):
        serial = self.phones.currentData()
        self.job(
            lambda _: adb.Phone(serial).info(),
            lambda d: self.infoText.setPlainText(
                "\n".join(f"{k}: {v}" for k, v in d.items())
            ),
        )

    def browse(self):
        if path := W.QFileDialog.getExistingDirectory(self, "Choose source"):
            self.folder.setText(path)

    def extra_roots(self):
        return tuple(r for r in self.grants.toPlainText().splitlines() if r)

    def probe(self):
        if not self.consent.isChecked():
            return self.status.setText("Confirm authorization first")
        serial = self.phones.currentData()
        extra = self.extra_roots()
        business = self.business.isChecked()

        def work(_):
            phone = adb.Phone(serial, extra, business)
            result = "\n".join(
                f"{state}   {path}" for path, state in phone.discover().items()
            )
            try:
                volumes = ", ".join(phone.volumes()) or "None reported"
            except OSError:
                volumes = "Unavailable"
            return result + "\nPublic mounts (not automatically scanned): " + volumes

        self.job(work, lambda msg: self.show_access(msg))

    def show_access(self, text):
        dialog = W.QMessageBox(self)
        dialog.setWindowTitle("Device root access")
        dialog.setTextFormat(C.Qt.PlainText)
        dialog.setText(text)
        dialog.exec()

    def access_log(self):
        self.show_access(
            "\n".join(
                f"{r['access']}   {r['path']}" for r in roots(self.scans.currentData())
            )
            or "No device probes recorded for this scan."
        )

    def save_scan(self):
        sid = self.scans.currentData()
        if not sid:
            return self.status.setText("Select a scan first")
        path = W.QFileDialog.getSaveFileName(
            self,
            "Save scan report",
            f"scan-{sid}.html",
            "Reports (*.json *.csv *.html *.pdf)",
        )[0]
        if path:
            self.job(
                lambda _: write(scan_report(sid), Path(path)),
                lambda p: self.status.setText(str(p)),
            )

    def scan(self):
        if not self.consent.isChecked():
            return self.status.setText("Confirm authorization first")
        folder = self.folder.text()
        serial = "" if folder else self.phones.currentData()
        args = (
            Path(folder) if folder else None,
            serial,
            self.business.isChecked(),
            self.mode.currentText().lower(),
            self.workers.value(),
        )
        try:
            filters = Filters.load(
                extensions=self.extensions.text(),
                from_date=self.since.text(),
                to_date=self.until.text(),
                min_bytes=int(self.low.text() or 0),
                max_bytes=int(self.high.text()) if self.high.text() else None,
            )
        except ValueError as error:
            return self.status.setText(str(error))
        extra = self.extra_roots()
        self.consent.setChecked(False)
        self.job(
            lambda cb: inventory(
                *args,
                progress=cb,
                control=self.control,
                filters=filters,
                extra_roots=extra,
            ),
            self.scanned,
            controllable=True,
        )

    def scanned(self, sid):
        self.refresh()
        self.nav.setCurrentRow(3)
        if query("select status from scans where id=?", sid)[0]["status"] != "Complete":
            self.status.setText(
                "Incomplete scan • check Root access and unreadable files"
            )

    def refresh(self):
        self.scans.blockSignals(True)
        self.scans.clear()
        for s in query("select * from scans order by id desc"):
            self.scans.addItem(
                f"#{s['id']}   {s['created'][:16]}   {s['status']}", s["id"]
            )
        self.scans.blockSignals(False)
        self.load()

    def load(self):
        self.rows = files(self.scans.currentData() or 0)
        self.kind.clear()
        self.kind.addItems(["All types", *sorted({r["kind"] for r in self.rows})])
        self.filter()
        counts = Counter(r["kind"] for r in self.rows)
        valid = [r for r in self.rows if r["sha256"]]
        dupes = duplicates(self.rows)
        stats = {
            "Files": len(self.rows),
            "Readable": len(valid),
            "Readable MiB": round(sum(r["size"] for r in valid) / 1048576, 2),
            **{
                k.title(): counts[k]
                for k in (
                    "images",
                    "videos",
                    "audio",
                    "documents",
                    "voice",
                    "stickers",
                    "backups",
                    "animations",
                    "thumbnails",
                )
            },
            "Duplicate members": len(dupes),
            "Suspect / corrupt": sum(
                r["status"].startswith(("Corrupt", "Suspect")) for r in self.rows
            ),
            "Unreadable": len(self.rows) - len(valid),
        }
        for card, (key, value) in zip(self.cards, stats.items()):
            card.setText(
                f'<span style="font-size:23px;font-weight:700">{value:,}</span><br>{key}'
            )

    def navigate(self, index):
        self.stack.setCurrentIndex([0, 1, 2, 3, 3, 3, 3, 4, 5, 6, 7][index])
        self.title.setText(self.nav.item(index).text())
        if index in (3, 4, 5, 6):
            self.kind.setCurrentIndex(0)
            self.filter()
        if index == 9:
            self.log.setPlainText(
                "\n".join(
                    f"{r['created'][:19]}   {r['recovery']}   {r['destination']}  {r['error']}"
                    for r in history()
                )
            )

    def filter(self):
        index = self.nav.currentRow()
        rows = duplicates(self.rows) if index == 6 else self.rows
        gallery = index == 4
        self.model.gallery = gallery
        try:
            minimum = int(self.minimum.text() or 0)
            after = (
                datetime.strptime(self.after.text(), "%Y-%m-%d").timestamp()
                if self.after.text()
                else None
            )
        except ValueError:
            return self.status.setText("Enter YYYY-MM-DD and integer bytes")
        q = self.search.text().casefold()
        kind = self.kind.currentText()
        rows = [
            r
            for r in rows
            if (
                not gallery
                or r["kind"] in ("images", "stickers", "animations", "thumbnails")
            )
            and (index != 5 or r["kind"] == "backups")
            and (self.kind.currentIndex() <= 0 or r["kind"] == kind)
            and q
            in (r["rel"] + " " + r["flags"] + " " + r["classification"]).casefold()
            and minimum <= r["size"]
            and (after is None or (r["modified"] or 0) >= after)
        ]
        self.model.replace(rows)
        self.table.verticalHeader().setDefaultSectionSize(90 if gallery else 34)
        self.table.setIconSize(C.QSize(100, 80))
        self.count.setText(f"{len(rows):,} results")
        self.note.setText(
            "Encrypted backups are copy-only. Use official WhatsApp Restore."
            if index == 5
            else "Double-click a row to preview. Source files are never overwritten."
        )

    def cache(self):
        if self.loading or self.busy or self.nav.currentRow() != 4:
            return
        first = max(0, self.table.rowAt(0))
        for i in range(first, min(len(self.model.rows), first + 12)):
            row = self.model.rows[i]
            key = row["id"]
            if key in self.model.icons:
                continue
            self.loading = True

            def loaded(data):
                self.loading = False
                pix = G.QPixmap()
                pix.loadFromData(data)
                self.model.icons[key] = G.QIcon(pix)
                if len(self.model.icons) > 256:
                    self.model.icons.pop(next(iter(self.model.icons)))
                self.table.viewport().update()

            self.job(lambda _: thumbnail(row), loaded, False, lambda _: loaded(b""))
            break

    def selected(self):
        return [
            self.model.rows[i.row()] for i in self.table.selectionModel().selectedRows()
        ]

    def preview(self):
        if not (rows := self.selected()):
            return self.status.setText("Select a result")

        def display(result):
            stack, p = result
            with stack:
                dialog = Preview(rows[0], self)
                try:
                    dialog.display(p)
                finally:
                    dialog.deleteLater()

        self.job(lambda _: prepare(rows[0], self.control), display, controllable=True)

    def export(self, archive=False):
        rows = self.selected()
        password = None
        if not rows:
            return self.status.setText("Select results first")
        if archive:
            path = W.QFileDialog.getSaveFileName(
                self, "New archive", "media.zip", "ZIP (*.zip)"
            )[0]
            if not path:
                return
            if not path.lower().endswith(".zip"):
                path += ".zip"
            secret, ok = W.QInputDialog.getText(
                self,
                "Encryption",
                "New passphrase (blank = no encryption)",
                W.QLineEdit.Password,
            )
            if not ok:
                return
            password = secret.encode() if secret else None
        else:
            path = W.QFileDialog.getExistingDirectory(self, "Destination")
        if path:
            self.job(
                lambda cb: recover(
                    rows,
                    Path(path),
                    password=password,
                    control=self.control,
                    progress=cb,
                ),
                lambda result: self.status.setText(
                    str(dict(Counter(r["recovery"] for r in result)))
                ),
                controllable=True,
            )

    def report(self):
        path = W.QFileDialog.getSaveFileName(
            self, "Save report", "recovery." + self.format.currentText()
        )[0]
        if path:
            self.job(
                lambda _: write(history(), Path(path)),
                lambda p: self.status.setText(str(p)),
            )

    def fix(self):
        if len(rows := self.selected()) != 1:
            return self.status.setText("Select one result first")
        action = self.action.currentText()
        path = W.QFileDialog.getSaveFileName(
            self,
            "Save derivative",
            "derived."
            + dict(image="png", thumbnail="jpg", audio="wav", remux="mp4")[action],
        )[0]

        def work(_):
            with source(rows[0]) as p:
                return repair(p, Path(path), action)

        if path:
            self.job(work, lambda p: self.status.setText("Saved " + str(p)))

    def ocr(self):
        if not (rows := self.selected()):
            return self.status.setText("Select an image first")

        def work(_):
            with source(rows[0]) as p:
                return ocr(p)

        self.job(work, self.answer.setPlainText)

    def ask(self):
        args = (
            self.modelname.text(),
            self.question.text(),
            "\n".join(r["rel"] for r in self.selected())
            + "\n"
            + self.answer.toPlainText(),
        )
        self.job(lambda _: ask(*args), self.answer.setPlainText)

    def closeEvent(self, event):
        if self.jobs:
            self.control.stop()
            self.status.setText("Waiting for workers. Close again after they finish.")
            event.ignore()
        else:
            event.accept()


def launch():
    os.environ["QT_FFMPEG_PROTOCOL_WHITELIST"] = "file"
    app = W.QApplication([])
    window = Window()
    window.show()
    app.exec()
