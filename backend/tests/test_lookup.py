"""Word lookup: /api/lookup."""

import anthropic
import httpx2
import pytest

from app import llm
from app.main import app
from tests.conftest import ANSWER, FakeClient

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
