"""Texts and pages: /api/texts."""

import sqlite3

from tests.conftest import create_text


def test_create_list_get_delete(client):
    text = create_text(client)
    assert text["word_count"] == 400
    assert text["chunk_count"] == 100
    assert text["position"] == 0

    assert [t["id"] for t in client.get("/api/texts").json()] == [text["id"]]
    assert client.get(f"/api/texts/{text['id']}").json()["title"] == "운수 좋은 날"

    assert client.delete(f"/api/texts/{text['id']}").status_code == 204
    assert client.get(f"/api/texts/{text['id']}").status_code == 404
    assert client.get("/api/texts").json() == []


def test_create_normalizes_body(client):
    text = create_text(client, body="첫 줄이다.\r\n둘째 줄이다.")
    page = client.get(f"/api/texts/{text['id']}/page").json()
    assert len(page["paragraphs"]) == 2


def test_create_rejects_blank_title_and_empty_body(client):
    assert client.post("/api/texts", json={"title": "  ", "body": "본문"}).status_code == 422
    response = client.post("/api/texts", json={"title": "제목", "body": "   "})
    assert response.status_code == 422
    assert "no text" in response.json()["detail"]


def test_page_segments_and_default_status(client):
    text = create_text(client)
    page = client.get(f"/api/texts/{text['id']}/page", params={"size": 300}).json()
    assert page["page"] == 0
    assert page["page_count"] == 2  # 400 words at 300 per page
    first = page["paragraphs"][0]
    assert "".join(s["text"] for s in first) == "1번째 문단이다. 밥을 먹었다."
    eat = next(s for s in first if s["text"] == "먹었다")
    assert eat["status"] == "new"
    assert eat["lemmas"] == [{"lemma": "먹다", "pos": "verb", "status": "new"}]


def test_status_comes_from_words_table(client, tmp_path):
    text = create_text(client)
    with sqlite3.connect(tmp_path / "test.db") as db:
        db.execute("INSERT INTO words (lemma, pos, status) VALUES ('먹다', 'verb', 'learning')")
        db.execute("INSERT INTO words (lemma, pos, status) VALUES ('밥', 'noun', 'known')")
    first = client.get(f"/api/texts/{text['id']}/page").json()["paragraphs"][0]
    status = {s["text"]: s.get("status") for s in first}
    assert status["먹었다"] == "learning"
    assert status["밥을"] == "known"


def test_position_survives_page_size_change(client):
    text = create_text(client)
    url = f"/api/texts/{text['id']}"
    assert client.put(f"{url}/position", json={"position": 60}).json()["position"] == 60
    for size in [50, 100, 300, 800]:
        page = client.get(f"{url}/page", params={"size": size}).json()
        assert page["start"] <= 60 < page["end"]


def test_page_by_number_and_by_chunk(client):
    text = create_text(client)
    url = f"/api/texts/{text['id']}/page"
    assert client.get(url, params={"size": 100, "page": 2}).json()["start"] == 50
    assert client.get(url, params={"size": 100, "at": 99}).json()["page"] == 3


def test_page_errors(client):
    text = create_text(client)
    url = f"/api/texts/{text['id']}"
    assert client.get(f"{url}/page", params={"page": 99}).status_code == 404
    assert client.get(f"{url}/page", params={"page": 0, "at": 0}).status_code == 422
    assert client.get(f"{url}/page", params={"size": 10}).status_code == 422
    assert client.put(f"{url}/position", json={"position": 100}).status_code == 422
    assert client.put(f"{url}/position", json={"position": -1}).status_code == 422
    assert client.get("/api/texts/999/page").status_code == 404
