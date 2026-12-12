import pytest
from PIL import Image


@pytest.fixture(autouse=True)
def state(monkeypatch, tmp_path):
    monkeypatch.setenv("WA_RECOVERX_HOME", str(tmp_path / "index"))


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "WhatsApp"
    sent = root / "Media" / "Sent"
    sent.mkdir(parents=True)
    Image.new("RGB", (21, 34), "red").save(sent / "one.jpg")
    (root / "copy.jpg").write_bytes((sent / "one.jpg").read_bytes())
    (root / "bad.png").write_bytes(b"broken")
    (root / "empty").touch()
    (root / "msgstore.db.crypt15").write_bytes(b"sealed")
    (root / "chat.txt").write_text(
        "12/1/25, 05:14 - Alex: नमस्ते 🎉\nsecond line\n[12/2/25, 06:15:00] Ana: one.jpg (file attached)",
        encoding="utf8",
    )
    return root
