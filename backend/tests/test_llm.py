from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app import llm
from app.db import connect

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
SENTENCE = "비가 추적추적 내리는 날이었다."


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


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.delenv("HANGUL_MODEL", raising=False)
    conn = connect(tmp_path / "test.db")
    yield conn
    conn.close()


def test_returns_claudes_answer(db):
    assert llm.lookup(db, FakeClient(), "내리는", SENTENCE, ["내리다"]) == ANSWER


def test_request_contents(db):
    client = FakeClient()
    llm.lookup(db, client, "내리는", SENTENCE, ["내리다"])
    request = client.calls[0]
    assert request["model"] == "claude-opus-5-5"
    assert request["output_config"] == {"effort": "low"}
    assert request["output_format"] is llm.Lookup
    assert request["fallbacks"] == "default"
    content = request["messages"][0]["content"]
    assert "<word>내리는</word>" in content and SENTENCE in content and "내리다" in content


def test_model_can_be_overridden(db, monkeypatch):
    monkeypatch.setenv("HANGUL_MODEL", "claude-haiku-5-5")
    client = FakeClient()
    llm.lookup(db, client, "내리는", SENTENCE, [])
    assert client.calls[0]["model"] == "claude-haiku-5-5"


class TestCache:
    def test_repeat_lookup_uses_cache(self, db):
        client = FakeClient()
        llm.lookup(db, client, "내리는", SENTENCE, ["내리다"])
        assert llm.lookup(db, client, "내리는", SENTENCE, ["내리다"]) == ANSWER
        assert len(client.calls) == 1

    def test_same_word_in_another_sentence_asks_again(self, db):
        client = FakeClient()
        llm.lookup(db, client, "내리는", SENTENCE, [])
        llm.lookup(db, client, "내리는", "눈이 내리는 밤이었다.", [])
        assert len(client.calls) == 2

    def test_prompt_version_change_asks_again(self, db, monkeypatch):
        client = FakeClient()
        llm.lookup(db, client, "내리는", SENTENCE, [])
        monkeypatch.setattr(llm, "PROMPT_VERSION", llm.PROMPT_VERSION + 1)
        llm.lookup(db, client, "내리는", SENTENCE, [])
        assert len(client.calls) == 2

    def test_corrupt_entry_is_replaced(self, db):
        client = FakeClient()
        llm.lookup(db, client, "내리는", SENTENCE, [])
        db.execute("UPDATE llm_cache SET response = '{\"lemma\": 1}'")
        assert llm.lookup(db, client, "내리는", SENTENCE, []) == ANSWER
        assert len(client.calls) == 2
        assert llm.lookup(db, client, "내리는", SENTENCE, []) == ANSWER  # fixed entry is used again
        assert len(client.calls) == 2

    def test_failures_are_not_cached(self, db):
        llm_error = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com"))
        with pytest.raises(llm.LLMError):
            llm.lookup(db, FakeClient(error=llm_error), "내리는", SENTENCE, [])
        assert db.execute("SELECT COUNT(*) FROM llm_cache").fetchone()[0] == 0


def _status_error(cls, status):
    request = httpx2.Request("POST", "https://api.anthropic.com")
    return cls("error", response=httpx2.Response(status, request=request), body=None)


class TestErrors:
    @pytest.mark.parametrize(
        "error, status",
        [
            (_status_error(anthropic.AuthenticationError, 401), 503),
            (_status_error(anthropic.RateLimitError, 429), 429),
            (_status_error(anthropic.InternalServerError, 500), 502),
            (anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com")), 503),
        ],
    )
    def test_api_errors_become_lookup_errors(self, db, error, status):
        with pytest.raises(llm.LLMError) as caught:
            llm.lookup(db, FakeClient(error=error), "내리는", SENTENCE, [])
        assert caught.value.status == status

    def test_refusal(self, db):
        reply = SimpleNamespace(stop_reason="refusal", parsed_output=None)
        with pytest.raises(llm.LLMError, match="declined") as caught:
            llm.lookup(db, FakeClient(reply=reply), "내리는", SENTENCE, [])
        assert caught.value.status == 422

    def test_incomplete_answer(self, db):
        reply = SimpleNamespace(stop_reason="max_tokens", parsed_output=None)
        with pytest.raises(llm.LLMError, match="incomplete"):
            llm.lookup(db, FakeClient(reply=reply), "내리는", SENTENCE, [])
