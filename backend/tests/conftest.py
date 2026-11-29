from types import SimpleNamespace

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app import llm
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


ANSWER = llm.Lookup(
    lemma="내리다",
    pos="verb",
    meaning="to fall (of rain or snow)",
    definition_ko="눈이나 비 따위가 오다.",
    meaning_in_context="Describes the rain falling that day.",
    grammar=[llm.GrammarPart(part="-는", pattern="-는", explanation="present-tense modifier")],
    hanja=None,
    notes=None,
    example=llm.Example(ko="눈이 내리는 밤이었다.", en="It was a night when snow was falling."),
)


class FakeClient:
    """Stands in for anthropic.Anthropic: records each request and returns a canned reply."""

    def __init__(self, reply=None, error=None):
        self.calls = []
        self.reply = reply or SimpleNamespace(stop_reason="end_turn", parsed_output=ANSWER)
        self.error = error
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.reply


STORY = "\n\n".join(f"{n}번째 문단이다. 밥을 먹었다." for n in range(1, 101))  # 100 paragraphs, 4 words each


def create_text(client, title="운수 좋은 날", body=STORY):
    response = client.post("/api/texts", json={"title": title, "body": body})
    assert response.status_code == 201, response.text
    return response.json()
