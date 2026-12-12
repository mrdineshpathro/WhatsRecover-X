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
    window.close()
