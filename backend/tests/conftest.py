import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("HANGUL_DB", str(tmp_path / "test.db"))
    return TestClient(app)


def make_pdf(*pages: list[str], encrypt: bool = False) -> bytes:
    """Build a PDF. Each page is a list of blocks; a block may contain line breaks."""
    doc = pymupdf.open()
    for blocks in pages:
        page = doc.new_page()
        y = 72
        for block in blocks:
            if block:
                page.insert_text((72, y), block, fontname="korea")
            y += 20 * (block.count("\n") + 1) + 30
    if encrypt:
        return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="secret")
    return doc.tobytes()
