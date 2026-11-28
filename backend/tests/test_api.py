import sqlite3

import anthropic
import httpx2
import pytest

from app import llm
from app.db import db_path as app_db_path
from app.main import app
from tests.conftest import ANSWER, FakeClient, make_pdf

STORY = "\n\n".join(f"{n}번째 문단이다. 밥을 먹었다." for n in range(1, 101))  # 100 paragraphs, 4 words each


def create(client, title="운수 좋은 날", body=STORY):
    response = client.post("/api/texts", json={"title": title, "body": body})
    assert response.status_code == 201, response.text
    return response.json()


def test_create_list_get_delete(client):
    text = create(client)
    assert text["word_count"] == 400
    assert text["chunk_count"] == 100
    assert text["position"] == 0

    assert [t["id"] for t in client.get("/api/texts").json()] == [text["id"]]
    assert client.get(f"/api/texts/{text['id']}").json()["title"] == "운수 좋은 날"

    assert client.delete(f"/api/texts/{text['id']}").status_code == 204
    assert client.get(f"/api/texts/{text['id']}").status_code == 404
    assert client.get("/api/texts").json() == []


def test_create_normalizes_body(client):
    text = create(client, body="첫 줄이다.\r\n둘째 줄이다.")
    page = client.get(f"/api/texts/{text['id']}/page").json()
    assert len(page["paragraphs"]) == 2


def test_create_rejects_blank_title_and_empty_body(client):
    assert client.post("/api/texts", json={"title": "  ", "body": "본문"}).status_code == 422
    response = client.post("/api/texts", json={"title": "제목", "body": "   "})
    assert response.status_code == 422
    assert "no text" in response.json()["detail"]


def test_page_segments_and_default_status(client):
    text = create(client)
    page = client.get(f"/api/texts/{text['id']}/page", params={"size": 300}).json()
    assert page["page"] == 0
    assert page["page_count"] == 2  # 400 words at 300 per page
    first = page["paragraphs"][0]
    assert "".join(s["text"] for s in first) == "1번째 문단이다. 밥을 먹었다."
    eat = next(s for s in first if s["text"] == "먹었다")
    assert eat["status"] == "new"
    assert eat["lemmas"] == [{"lemma": "먹다", "pos": "verb", "status": "new"}]


def test_status_comes_from_words_table(client, tmp_path):
    text = create(client)
    with sqlite3.connect(tmp_path / "test.db") as db:
        db.execute("INSERT INTO words (lemma, pos, status) VALUES ('먹다', 'verb', 'learning')")
        db.execute("INSERT INTO words (lemma, pos, status) VALUES ('밥', 'noun', 'known')")
    first = client.get(f"/api/texts/{text['id']}/page").json()["paragraphs"][0]
    status = {s["text"]: s.get("status") for s in first}
    assert status["먹었다"] == "learning"
    assert status["밥을"] == "known"


def test_position_survives_page_size_change(client):
    text = create(client)
    url = f"/api/texts/{text['id']}"
    assert client.put(f"{url}/position", json={"position": 60}).json()["position"] == 60
    for size in [50, 100, 300, 800]:
        page = client.get(f"{url}/page", params={"size": size}).json()
        assert page["start"] <= 60 < page["end"]


def test_page_by_number_and_by_chunk(client):
    text = create(client)
    url = f"/api/texts/{text['id']}/page"
    assert client.get(url, params={"size": 100, "page": 2}).json()["start"] == 50
    assert client.get(url, params={"size": 100, "at": 99}).json()["page"] == 3


def test_page_errors(client):
    text = create(client)
    url = f"/api/texts/{text['id']}"
    assert client.get(f"{url}/page", params={"page": 99}).status_code == 404
    assert client.get(f"{url}/page", params={"page": 0, "at": 0}).status_code == 422
    assert client.get(f"{url}/page", params={"size": 10}).status_code == 422
    assert client.put(f"{url}/position", json={"position": 100}).status_code == 422
    assert client.put(f"{url}/position", json={"position": -1}).status_code == 422
    assert client.get("/api/texts/999/page").status_code == 404


def test_preview_txt_in_cp949(client):
    files = {"file": ("봄봄.txt", "장인님! 인제 저.\n성례시켜 주세요.".encode("cp949"), "text/plain")}
    response = client.post("/api/import/preview", files=files)
    assert response.status_code == 200
    assert response.json() == {"title": "봄봄", "body": "장인님! 인제 저.\n\n성례시켜 주세요."}


def test_preview_pdf(client):
    files = {"file": ("story.PDF", make_pdf(["첫 문단이다.", "둘째 문단이다."]), "application/pdf")}
    response = client.post("/api/import/preview", files=files)
    assert response.json() == {"title": "story", "body": "첫 문단이다.\n\n둘째 문단이다."}


def test_preview_errors(client):
    scan = {"file": ("scan.pdf", make_pdf([""]), "application/pdf")}
    response = client.post("/api/import/preview", files=scan)
    assert response.status_code == 422
    assert "no text layer" in response.json()["detail"]

    docx = {"file": ("essay.docx", b"PK\x03\x04", "application/octet-stream")}
    assert client.post("/api/import/preview", files=docx).status_code == 415


def test_preview_too_large(client, monkeypatch):
    monkeypatch.setattr("app.importers.MAX_UPLOAD_BYTES", 10)
    files = {"file": ("big.txt", b"x" * 11, "text/plain")}
    assert client.post("/api/import/preview", files=files).status_code == 413


def test_preview_does_not_save(client):
    client.post("/api/import/preview", files={"file": ("a.txt", "본문이다.".encode(), "text/plain")})
    assert client.get("/api/texts").json() == []


PARAGRAPH = "비가 왔다. 그날은 비가 추적추적 내리는 날이었다."


@pytest.fixture
def claude():
    fake = FakeClient()
    app.dependency_overrides[llm.get_client] = lambda: fake
    yield fake
    app.dependency_overrides.pop(llm.get_client)


def ask(client, surface, offset, paragraph=PARAGRAPH, hints=("내리다",)):
    return client.post(
        "/api/lookup", json={"surface": surface, "paragraph": paragraph, "offset": offset, "hints": list(hints)}
    )


class TestLookup:
    def test_returns_explanation(self, client, claude):
        response = ask(client, "내리는", PARAGRAPH.index("내리는"))
        assert response.status_code == 200, response.text
        assert response.json() == ANSWER.model_dump()

    def test_sends_only_the_words_sentence(self, client, claude):
        ask(client, "내리는", PARAGRAPH.index("내리는"))
        content = claude.calls[0]["messages"][0]["content"]
        assert "<sentence>그날은 비가 추적추적 내리는 날이었다.</sentence>" in content
        assert "내리다" in content

    def test_offset_picks_which_occurrence(self, client, claude):
        ask(client, "비가", 0)
        ask(client, "비가", PARAGRAPH.index("비가", 1))
        sentences = [c["messages"][0]["content"].split("</sentence>")[0] for c in claude.calls]
        assert sentences == ["<sentence>비가 왔다.", "<sentence>그날은 비가 추적추적 내리는 날이었다."]

    def test_repeat_lookup_is_cached(self, client, claude):
        ask(client, "내리는", PARAGRAPH.index("내리는"))
        ask(client, "내리는", PARAGRAPH.index("내리는"))
        assert len(claude.calls) == 1

    def test_long_sentence_is_trimmed_around_the_word(self, client, claude):
        paragraph = "가나다 " * 500 + "내리는 " + "라마바 " * 500  # no sentence punctuation
        response = ask(client, "내리는", paragraph.index("내리는"), paragraph=paragraph)
        assert response.status_code == 200, response.text
        sentence = claude.calls[0]["messages"][0]["content"].split("</sentence>")[0]
        assert "내리는" in sentence and len(sentence) <= 620

    @pytest.mark.parametrize(
        "surface, offset",
        [
            ("내리는", 0),  # wrong position
            ("내리는", 10_000),  # past the end
            (" ", 2),  # blank word
            ("", 0),  # empty word
            ("내리는", -1),  # negative offset
        ],
    )
    def test_bad_position_rejected(self, client, claude, surface, offset):
        assert ask(client, surface, offset).status_code == 422
        assert claude.calls == []

    def test_too_many_hints_rejected(self, client, claude):
        response = ask(client, "내리는", PARAGRAPH.index("내리는"), hints=["말"] * 11)
        assert response.status_code == 422

    def test_claude_errors_are_shown(self, client):
        request = httpx2.Request("POST", "https://api.anthropic.com")
        error = anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=request), body=None)
        app.dependency_overrides[llm.get_client] = lambda: FakeClient(error=error)
        try:
            response = ask(client, "내리는", PARAGRAPH.index("내리는"))
        finally:
            app.dependency_overrides.pop(llm.get_client)
        assert response.status_code == 503
        assert "ANTHROPIC_API_KEY" in response.json()["detail"]


class TestWords:
    """PUT /api/words. STORY's paragraphs are "N번째 문단이다. 밥을 먹었다." (먹었다 → 먹다)."""

    def context(self, text_id, paragraph=None, surface="먹었다"):
        paragraph = paragraph or "1번째 문단이다. 밥을 먹었다."
        return {"text_id": text_id, "surface": surface, "paragraph": paragraph, "offset": paragraph.index(surface)}

    def put(self, client, **fields):
        return client.put("/api/words", json={"lemma": "먹다", "pos": "verb", **fields})

    def contexts(self):
        db = sqlite3.connect(app_db_path())
        rows = db.execute("SELECT text_id, surface, sentence FROM contexts").fetchall()
        db.close()
        return rows

    def test_save_shows_as_learning_on_the_page(self, client):
        text = create(client)
        response = self.put(client, status="learning", meaning="to eat", details=ANSWER.model_dump(),
                            context=self.context(text["id"]))
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "learning"
        page = client.get(f"/api/texts/{text['id']}/page", params={"page": 0}).json()
        word = next(s for s in page["paragraphs"][0] if s["text"] == "먹었다")
        assert word["status"] == "learning"

    def test_status_change_keeps_meaning(self, client):
        self.put(client, status="learning", meaning="to eat")
        response = self.put(client, status="known")
        assert response.json() == {**response.json(), "status": "known", "meaning": "to eat"}

    def test_reset_to_new(self, client):
        self.put(client, status="known")
        assert self.put(client, status="new").json()["status"] == "new"

    def test_saved_sentence_is_stored_once(self, client):
        text = create(client)
        self.put(client, status="learning", context=self.context(text["id"]))
        self.put(client, status="learning", context=self.context(text["id"]))
        assert self.contexts() == [(text["id"], "먹었다", "밥을 먹었다.")]

    def test_another_sentence_is_added(self, client):
        text = create(client)
        self.put(client, status="learning", context=self.context(text["id"]))
        self.put(client, status="learning", context=self.context(text["id"], "2번째 문단이다. 또 먹었다."))
        assert [row[2] for row in self.contexts()] == ["밥을 먹었다.", "또 먹었다."]

    def test_sentence_survives_deleting_the_text(self, client):
        text = create(client)
        self.put(client, status="learning", context=self.context(text["id"]))
        client.delete(f"/api/texts/{text['id']}")
        assert self.contexts() == [(None, "먹었다", "밥을 먹었다.")]

    def test_context_for_missing_text_rejected(self, client):
        assert self.put(client, status="learning", context=self.context(999)).status_code == 404

    def test_context_with_wrong_offset_rejected(self, client):
        text = create(client)
        context = {**self.context(text["id"]), "offset": 0}
        assert self.put(client, status="learning", context=context).status_code == 422

    @pytest.mark.parametrize(
        "fields",
        [
            {"status": "mastered"},  # not a status
            {"status": "known", "pos": "verbish"},  # not a part of speech
            {"status": "known", "lemma": "  "},  # blank
            {"status": "known", "lemma": "가" * 51},  # too long
        ],
    )
    def test_bad_input_rejected(self, client, fields):
        assert self.put(client, **fields).status_code == 422
