"""Virtual result table and on-demand media previews."""

from pathlib import Path

from PIL import Image, ImageOps
from PySide6 import QtCore as C
from PySide6 import QtGui as G
from PySide6 import QtWidgets as W

from core.chat_parser import read_chat
from core.file_validator import kind
from core.storage_scanner import source, stream


class Files(C.QAbstractTableModel):
    columns = (
        "rel",
        "kind",
        "size",
        "status",
        "modified",
        "id",
        "classification",
        "flags",
    )

    def __init__(self):
        super().__init__()
        self.rows = []
        self.icons = {}
        self.gallery = False

    def rowCount(self, parent=C.QModelIndex()):
        return len(self.rows)

    def columnCount(self, parent=C.QModelIndex()):
        return len(self.columns)

    def data(self, index, role=C.Qt.DisplayRole):
        if not index.isValid():
            return None
        r = self.rows[index.row()]
        key = self.columns[index.column()]
        if role == C.Qt.DecorationRole and self.gallery and not index.column():
            return self.icons.get(r["id"])
        if role == C.Qt.DisplayRole:
            if key == "modified":
                return (
                    C.QDateTime.fromSecsSinceEpoch(int(r[key])).toString("yyyy-MM-dd")
                    if r[key] is not None
                    else "—"
                )
            return r[key]

    def replace(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def sort(self, col, order):
        if col >= 0:
            self.replace(
                sorted(
                    self.rows,
                    key=lambda r: (
                        r[self.columns[col]]
                        or (0 if col == 4 else 0 if col in (2, 5) else "")
                    ),
                    reverse=order == C.Qt.DescendingOrder,
                )
            )


def thumbnail(row: dict) -> bytes:
    import io

    with source(row) as p, Image.open(p) as im:
        if im.width * im.height > 40000000:
            raise ValueError("Image too large")
        im.thumbnail((100, 80))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "PNG")
        return buf.getvalue()


class Preview(W.QDialog):
    def __init__(self, row, parent):
        super().__init__(parent)
        self.resize(880, 660)
        self.setWindowTitle(Path(row["rel"]).name)
        self.box = W.QVBoxLayout(self)
        self.player = None
        details = W.QPlainTextEdit()
        details.setReadOnly(True)
        details.setMaximumHeight(140)
        details.setPlainText(
            "\n".join(f"{k}   {v}" for k, v in row.items() if k != "visual")
        )
        self.box.addWidget(details)

    def display(self, p: Path):
        category = kind(p.name)
        if category in ("images", "stickers", "thumbnails", "animations"):
            from PIL.ImageQt import ImageQt

            with Image.open(p) as im:
                if im.width * im.height > 40000000:
                    raise ValueError("Too large to preview")
                im.thumbnail((1800, 1200))
                pix = G.QPixmap.fromImage(
                    ImageQt(ImageOps.exif_transpose(im).convert("RGBA"))
                )
            label = W.QLabel()
            label.setPixmap(pix)
            label.setAlignment(C.Qt.AlignCenter)
            scroll = W.QScrollArea()
            scroll.setWidget(label)
            scroll.setWidgetResizable(True)
            self.box.addWidget(scroll)
            button = W.QPushButton("Full screen")
            button.clicked.connect(self.showFullScreen)
            self.box.addWidget(button)
        elif category in ("videos", "audio", "voice"):
            import filetype

            with p.open("rb") as f:
                sig = filetype.guess(f.read(8192))
            if not sig or not sig.mime.startswith(
                ("audio/", "video/", "application/ogg")
            ):
                raise ValueError("Unsupported media signature")
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget

            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.player.setAudioOutput(self.audio)
            video = QVideoWidget()
            self.box.addWidget(video)
            self.player.setVideoOutput(video)
            self.player.setSource(C.QUrl.fromLocalFile(str(p)))
            for title, fn in [("Play", self.player.play), ("Pause", self.player.pause)]:
                b = W.QPushButton(title)
                b.clicked.connect(fn)
                self.box.addWidget(b)
        elif p.suffix.lower() == ".pdf":
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtPdfWidgets import QPdfView

            self.doc = QPdfDocument(self)
            if self.doc.load(str(p)) != QPdfDocument.Error.None_:
                raise ValueError("Cannot load PDF")
            view = QPdfView()
            view.setDocument(self.doc)
            view.setPageMode(QPdfView.PageMode.MultiPage)
            self.box.addWidget(view)
        elif p.suffix.lower() in (".txt", ".csv", ".json", ".zip"):
            text = W.QPlainTextEdit()
            text.setReadOnly(True)
            self.box.addWidget(text)
            if p.suffix.lower() in (".zip", ".txt"):
                try:
                    content = "\n".join(
                        f"{r['date']} {r['time']}   {r['sender']}   {r['message']}"
                        for r in read_chat(p)
                    )[:1000000]
                except ValueError:
                    if p.suffix.lower() == ".zip":
                        raise
                    content = ""
            else:
                content = ""
            if not content:
                with p.open("rb") as f:
                    content = f.read(1000000).decode(errors="replace")
            text.setPlainText(content)
            search = W.QLineEdit()
            search.setPlaceholderText("Find in conversation • Enter")
            search.returnPressed.connect(lambda: text.find(search.text()))
            self.box.addWidget(search)
        self.exec()
        if self.player:
            self.player.stop()
            self.player.setSource(C.QUrl())
        if hasattr(self, "doc"):
            self.doc.close()


def prepare(row, control):
    from contextlib import ExitStack

    stack = ExitStack()
    try:
        path = stack.enter_context(source(row, control))
        with path.open("rb") as f:
            if stream(f, control=control)[1] != row["sha256"]:
                raise ValueError("File changed. Please rescan.")
        return stack, path
    except BaseException:
        stack.close()
        raise
