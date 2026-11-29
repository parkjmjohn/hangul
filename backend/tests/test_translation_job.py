"""The translation job: translation_job.create and run. Claude is faked; nothing runs in the background."""

import json
from types import SimpleNamespace

import pytest
from anthropic.types.beta import BetaTextBlock

from app import llm, translation, translation_job
from app.db import connect

# Six paragraphs of five words. With BATCH_WORDS = 10, that's three batches of two.
ENGLISH = [f"Paragraph {n} has five words." for n in range(6)]
BODY = "\n\n".join(ENGLISH)
GUIDE = translation.Guide(characters=[], speech_levels=[], terms=[], tone="Plain.")


class EchoClient:
    """A fake Claude: writes the guide, and "translates" each paragraph as 한:<english>.

    `script` maps a call number (0 = the guide) to an exception to raise instead, or a function
    to run first (e.g. deleting the text mid-run).
    """

    def __init__(self, script=None):
        self.calls = []
        self.script = script or {}
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **request):
        number = len(self.calls)
        self.calls.append(request)
        action = self.script.get(number)
        if isinstance(action, Exception):
            raise action
        if callable(action):
            action()
        usage = SimpleNamespace(input_tokens=4, cache_read_input_tokens=100 * number, cache_creation_input_tokens=10, output_tokens=5)
        if request["output_format"] is translation.Guide:
            parsed = GUIDE
        else:
            sent = json.loads(request["messages"][-1]["content"])["paragraphs"]
            parsed = translation.Translation(paragraphs=[translation.Paragraph(n=p["n"], ko=f"한:{p['en']}") for p in sent])
        content = [BetaTextBlock(type="text", text=parsed.model_dump_json())]
        return SimpleNamespace(stop_reason="end_turn", parsed_output=parsed, content=content, usage=usage)

    def batches_sent(self):
        """The English paragraphs of each batch request, in order."""
        return [
            [p["en"] for p in json.loads(c["messages"][-1]["content"])["paragraphs"]]
            for c in self.calls
            if c["output_format"] is translation.Translation
        ]


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(translation_job, "BATCH_WORDS", 10)
    conn = connect(tmp_path / "test.db")
    yield conn
    conn.close()


@pytest.fixture
def waits():
    """Stands in for time.sleep: records how long the job would have waited."""
    return []


def add_text(db, body=BODY, title="The Bakery"):
    text_id = db.execute("INSERT INTO texts (title, body, word_count) VALUES (?, ?, ?)", (title, body, len(body.split()))).lastrowid
    db.commit()
    return db.execute("SELECT * FROM texts WHERE id = ?", (text_id,)).fetchone()


def run(db, client, text_id, waits):
    translation_job.run(db, client, text_id, sleep=waits.append)


def job(db, text_id):
    return db.execute("SELECT * FROM translations WHERE text_id = ?", (text_id,)).fetchone()


def korean_body(db, text_id):
    return db.execute("SELECT body FROM texts WHERE id = ?", (text_id,)).fetchone()["body"].split("\n\n")


def unavailable():
    return llm.Unavailable("Couldn't reach Claude.", 503)


def incomplete():
    return llm.Incomplete("Claude's answer was incomplete.", 502)


class TestPlanBatches:
    @pytest.mark.parametrize(
        "words, batches",
        [
            ([5, 5, 5], [0, 0, 1]),  # 10 words fit in a batch
            ([6, 6], [0, 1]),  # the second would go over
            ([30], [0]),  # a huge paragraph is its own batch, not split
            ([2, 30, 2], [0, 1, 2]),
        ],
    )
    def test_groups_whole_paragraphs(self, db, words, batches):
        paragraphs = [" ".join(["word"] * w) for w in words]
        assert translation_job.plan_batches(paragraphs) == batches


class TestCreate:
    def test_creates_an_empty_korean_text(self, db):
        text_id = translation_job.create(db, add_text(db), "topik3")
        text = db.execute("SELECT * FROM texts WHERE id = ?", (text_id,)).fetchone()
        assert (text["title"], text["body"]) == ("The Bakery (TOPIK 3)", "")
        assert job(db, text_id)["batch_count"] == 3
        assert job(db, text_id)["status"] == "running"

    def test_literary_title(self, db):
        text_id = translation_job.create(db, add_text(db), "literary")
        assert db.execute("SELECT title FROM texts WHERE id = ?", (text_id,)).fetchone()[0] == "The Bakery (Literary)"

    def test_korean_text_rejected(self, db):
        with pytest.raises(translation_job.NotEnglish):
            translation_job.create(db, add_text(db, body="비가 추적추적 내리는 날이었다. Seoul."), "topik3")

    def test_too_long_rejected(self, db, monkeypatch):
        monkeypatch.setattr(translation, "MAX_WORDS", 20)
        with pytest.raises(translation.TooLong):
            translation_job.create(db, add_text(db), "topik3")
        assert db.execute("SELECT COUNT(*) FROM texts").fetchone()[0] == 1  # nothing created

    def test_unknown_level_rejected(self, db):
        with pytest.raises(ValueError):
            translation_job.create(db, add_text(db), "topik9")

    def test_several_levels_of_one_text(self, db):
        source = add_text(db)
        assert translation_job.create(db, source, "topik3") != translation_job.create(db, source, "literary")

    def test_deleting_the_english_keeps_the_korean(self, db):
        source = add_text(db)
        text_id = translation_job.create(db, source, "topik3")
        db.execute("DELETE FROM texts WHERE id = ?", (source["id"],))
        assert job(db, text_id)["source_id"] is None


class TestRun:
    def test_translates_everything_in_order(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        client = EchoClient()
        run(db, client, text_id, waits)
        assert client.batches_sent() == [ENGLISH[0:2], ENGLISH[2:4], ENGLISH[4:6]]
        assert korean_body(db, text_id) == [f"한:{p}" for p in ENGLISH]
        done = job(db, text_id)
        assert (done["status"], done["batches_done"], done["error"]) == ("done", 3, None)
        assert translation.Guide.model_validate_json(done["guide"]) == GUIDE

    def test_each_batch_continues_the_conversation(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        client = EchoClient()
        run(db, client, text_id, waits)
        sizes = [len(c["messages"]) for c in client.calls]
        assert sizes == [1, 3, 5, 7]  # book; +guide +batch 1; +Korean 1 +batch 2; ...
        assert len(json.loads(job(db, text_id)["conversation"])) == 8

    def test_token_counts_saved_per_call(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        run(db, EchoClient(), text_id, waits)
        usage = json.loads(job(db, text_id)["usage"])
        assert [u["cache_read"] for u in usage] == [0, 100, 200, 300]

    def test_korean_text_grows_batch_by_batch(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        seen = []
        client = EchoClient(script={2: lambda: seen.append(korean_body(db, text_id))})  # during batch 2
        run(db, client, text_id, waits)
        assert seen == [[f"한:{p}" for p in ENGLISH[0:2]]]

    def test_finished_job_does_nothing(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        run(db, EchoClient(), text_id, waits)
        again = EchoClient()
        run(db, again, text_id, waits)
        assert again.calls == []


class TestFailures:
    def test_temporary_failure_is_retried(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        run(db, EchoClient(script={1: unavailable()}), text_id, waits)
        assert job(db, text_id)["status"] == "done"
        assert waits == [10]

    def test_garbled_answer_is_retried(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        run(db, EchoClient(script={2: incomplete()}), text_id, waits)
        assert job(db, text_id)["status"] == "done"

    def test_gives_up_after_three_tries(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        run(db, EchoClient(script={2: incomplete(), 3: incomplete(), 4: incomplete()}), text_id, waits)
        failed = job(db, text_id)
        assert (failed["status"], failed["batches_done"]) == ("failed", 1)
        assert "incomplete" in failed["error"]
        assert waits == [10, 20]

    def test_resume_continues_where_it_stopped(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        first = EchoClient(script={2: unavailable(), 3: unavailable(), 4: unavailable()})
        run(db, first, text_id, waits)
        conversation = json.loads(job(db, text_id)["conversation"])

        second = EchoClient()
        run(db, second, text_id, waits)
        assert second.batches_sent() == [ENGLISH[2:4], ENGLISH[4:6]]  # no guide, no batch 1 again
        assert second.calls[0]["messages"][:-1] == conversation
        assert korean_body(db, text_id) == [f"한:{p}" for p in ENGLISH]
        assert job(db, text_id)["status"] == "done"

    def test_no_api_key_fails_without_retrying(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        client = EchoClient(script={0: llm.LLMError("No valid Claude API key.", 503)})
        run(db, client, text_id, waits)
        assert (job(db, text_id)["status"], len(client.calls), waits) == ("failed", 1, [])

    def test_refused_passage_keeps_its_english_and_goes_on(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")
        client = EchoClient(script={2: llm.Refused("Claude declined to translate this passage.", 422)})
        run(db, client, text_id, waits)
        assert korean_body(db, text_id) == [f"한:{ENGLISH[0]}", f"한:{ENGLISH[1]}", ENGLISH[2], ENGLISH[3], f"한:{ENGLISH[4]}", f"한:{ENGLISH[5]}"]
        refused = [r["n"] for r in db.execute("SELECT n FROM translated_paragraphs WHERE refused = 1")]
        assert refused == [2, 3]
        assert len(client.calls[3]["messages"]) == 5  # the refused batch isn't in the conversation
        assert job(db, text_id)["status"] == "done"

    def test_deleting_the_text_stops_the_job(self, db, waits):
        text_id = translation_job.create(db, add_text(db), "topik3")

        def delete():
            db.execute("DELETE FROM texts WHERE id = ?", (text_id,))
            db.commit()

        client = EchoClient(script={1: delete})  # deleted while batch 1 is being translated
        run(db, client, text_id, waits)
        assert len(client.calls) == 2  # batch 2 is never sent
        assert job(db, text_id) is None
        assert db.execute("SELECT COUNT(*) FROM translated_paragraphs").fetchone()[0] == 0
