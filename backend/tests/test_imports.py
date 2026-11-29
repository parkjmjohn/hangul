"""Upload preview: /api/import/preview."""

from tests.conftest import make_pdf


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
