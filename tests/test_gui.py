import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_workflow(tree, monkeypatch):
    try:
        from gui.gallery import prepare, thumbnail
        from gui.main_window import W, Window
    except ImportError as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(str(error))
    monkeypatch.setattr("shutil.which", lambda _: None)
    app = W.QApplication.instance() or W.QApplication([])
    window = Window()
    window.show()
    window.nav.setCurrentRow(2)
    window.folder.setText(str(tree))
    window.consent.setChecked(True)
    window.scan()
    end = time.monotonic() + 12
    while window.jobs and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert len(window.rows) == 6, window.status.text()
    window.search.setText("copy.jpg")
    assert window.model.rowCount() == 1
    window.table.selectAll()
    row = window.selected()[0]
    assert thumbnail(row).startswith(b"\x89PNG")
    stack, p = prepare(row, window.control)
    with stack:
        assert p.name == "copy.jpg"
    window.search.clear()
    window.nav.setCurrentRow(6)
    assert window.model.rowCount() == 2
    window.nav.setCurrentRow(5)
    assert window.model.rowCount() == 1
    window.nav.setCurrentRow(2)
    window.extensions.setText("jpg")
    window.low.setText("1")
    window.high.setText("50000")
    window.consent.setChecked(True)
    window.scan()
    end = time.monotonic() + 12
    while window.jobs and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert len(window.rows) == 2, window.status.text()
    window.search.setText("Sent")
    assert window.model.rowCount() == 1
    path = tree.parent / "inventory.json"
    monkeypatch.setattr(W.QFileDialog, "getSaveFileName", lambda *args: (str(path), ""))
    window.save_scan()
    end = time.monotonic() + 12
    while window.jobs and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    import json

    report = json.loads(path.read_text(encoding="utf8"))
    assert [row["record"] for row in report] == ["file", "file", "root"]
    window.close()
