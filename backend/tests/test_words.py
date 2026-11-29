"""Word status and saved sentences: /api/words."""

import sqlite3

import pytest

from app.db import db_path as app_db_path
from tests.conftest import ANSWER, create_text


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
        text = create_text(client)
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
        text = create_text(client)
        self.put(client, status="learning", context=self.context(text["id"]))
        self.put(client, status="learning", context=self.context(text["id"]))
        assert self.contexts() == [(text["id"], "먹었다", "밥을 먹었다.")]

    def test_another_sentence_is_added(self, client):
        text = create_text(client)
        self.put(client, status="learning", context=self.context(text["id"]))
        self.put(client, status="learning", context=self.context(text["id"], "2번째 문단이다. 또 먹었다."))
        assert [row[2] for row in self.contexts()] == ["밥을 먹었다.", "또 먹었다."]

    def test_sentence_survives_deleting_the_text(self, client):
        text = create_text(client)
        self.put(client, status="learning", context=self.context(text["id"]))
        client.delete(f"/api/texts/{text['id']}")
        assert self.contexts() == [(None, "먹었다", "밥을 먹었다.")]

    def test_context_for_missing_text_rejected(self, client):
        assert self.put(client, status="learning", context=self.context(999)).status_code == 404

    def test_context_with_wrong_offset_rejected(self, client):
        text = create_text(client)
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


class TestMarkKnown:
    """POST /api/words/known: finishing a page marks the words you didn't click as known."""

    def known(self, client, *words):
        return client.post("/api/words/known", json={"words": [{"lemma": l, "pos": p} for l, p in words]})

    def statuses(self):
        db = sqlite3.connect(app_db_path())
        rows = dict(db.execute("SELECT lemma || '/' || pos, status FROM words").fetchall())
        db.close()
        return rows

    def test_unseen_and_new_words_become_known(self, client):
        client.put("/api/words", json={"lemma": "밥", "pos": "noun", "status": "new"})
        response = self.known(client, ("밥", "noun"), ("먹다", "verb"))
        assert response.json() == {"marked": 2}
        assert self.statuses() == {"밥/noun": "known", "먹다/verb": "known"}

    @pytest.mark.parametrize("status", ["learning", "ignored", "known"])
    def test_other_statuses_are_kept(self, client, status):
        client.put("/api/words", json={"lemma": "먹다", "pos": "verb", "status": status, "meaning": "to eat"})
        assert self.known(client, ("먹다", "verb")).json() == {"marked": 0}
        assert self.statuses() == {"먹다/verb": status}

    def test_same_form_with_another_pos_is_separate(self, client):
        client.put("/api/words", json={"lemma": "감다", "pos": "verb", "status": "learning"})
        self.known(client, ("감다", "adjective"))
        assert self.statuses() == {"감다/verb": "learning", "감다/adjective": "known"}

    def test_repeats_count_once(self, client):
        assert self.known(client, ("먹다", "verb"), ("먹다", "verb"), (" 먹다 ", "verb")).json() == {"marked": 1}

    def test_shows_as_known_on_the_page(self, client):
        text = create_text(client)
        self.known(client, ("먹다", "verb"))
        page = client.get(f"/api/texts/{text['id']}/page", params={"page": 0}).json()
        assert next(s for s in page["paragraphs"][0] if s["text"] == "먹었다")["status"] == "known"

    def test_empty_list_is_fine(self, client):
        assert self.known(client).json() == {"marked": 0}

    @pytest.mark.parametrize(
        "words",
        [
            [{"lemma": "  ", "pos": "verb"}],  # blank
            [{"lemma": "먹다", "pos": "verbish"}],  # not a part of speech
            [{"lemma": "가" * 51, "pos": "noun"}],  # too long
            [{"lemma": "먹다", "pos": "verb"}] * 5001,  # too many
        ],
    )
    def test_bad_input_rejected(self, client, words):
        assert client.post("/api/words/known", json={"words": words}).status_code == 422
        assert self.statuses() == {}
