import sqlite3
from pathlib import PurePath
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import importers, nlp, paging
from .db import get_db
from .importers import TextImportError

app = FastAPI(title="Hangul")
Db = Annotated[sqlite3.Connection, Depends(get_db)]

STATUS_RANK = {"new": 0, "learning": 1, "known": 2, "ignored": 2}


@app.exception_handler(TextImportError)
def _import_error(_: Request, exc: TextImportError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


class TextIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(max_length=importers.MAX_TEXT_CHARS * 2)  # normalized and re-checked below
    source: str | None = Field(default=None, max_length=500)


class TextSummary(BaseModel):
    id: int
    title: str
    source: str | None
    word_count: int
    position: int
    chunk_count: int
    created_at: str


class Preview(BaseModel):
    title: str
    body: str


class PositionIn(BaseModel):
    position: int = Field(ge=0)


def _summary(row: sqlite3.Row) -> TextSummary:
    return TextSummary(
        id=row["id"],
        title=row["title"],
        source=row["source"],
        word_count=row["word_count"],
        position=row["position"],
        chunk_count=len(paging.chunk(row["body"])),
        created_at=row["created_at"],
    )


def _get_text(db: sqlite3.Connection, text_id: int) -> sqlite3.Row:
    row = db.execute("SELECT * FROM texts WHERE id = ?", (text_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Text not found.")
    return row


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/import/preview")
async def preview_upload(file: UploadFile) -> Preview:
    """Extract text from an uploaded .txt or .pdf without saving it."""
    data = await file.read(importers.MAX_UPLOAD_BYTES + 1)
    if len(data) > importers.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "This file is too large (limit 20 MB).")
    name = PurePath(file.filename or "untitled")
    suffix = name.suffix.lower()
    if suffix == ".txt":
        body = importers.normalize(importers.decode_txt(data))
    elif suffix == ".pdf":
        body = importers.extract_pdf(data)
    else:
        raise HTTPException(415, "Only .txt and .pdf files are supported.")
    return Preview(title=name.stem[:200] or "Untitled", body=body)


@app.post("/api/texts", status_code=201)
def create_text(text: TextIn, db: Db) -> TextSummary:
    title = text.title.strip()
    if not title:
        raise HTTPException(422, "Give the text a title.")
    body = importers.normalize(text.body)
    cursor = db.execute(
        "INSERT INTO texts (title, source, body, word_count) VALUES (?, ?, ?, ?)",
        (title, text.source, body, len(body.split())),
    )
    db.commit()
    return _summary(_get_text(db, cursor.lastrowid))


@app.get("/api/texts")
def list_texts(db: Db) -> list[TextSummary]:
    rows = db.execute("SELECT * FROM texts ORDER BY created_at DESC, id DESC").fetchall()
    return [_summary(r) for r in rows]


@app.get("/api/texts/{text_id}")
def get_text(text_id: int, db: Db) -> TextSummary:
    return _summary(_get_text(db, text_id))


@app.delete("/api/texts/{text_id}", status_code=204)
def delete_text(text_id: int, db: Db) -> None:
    _get_text(db, text_id)
    db.execute("DELETE FROM texts WHERE id = ?", (text_id,))
    db.commit()


@app.put("/api/texts/{text_id}/position")
def save_position(text_id: int, body: PositionIn, db: Db) -> TextSummary:
    row = _get_text(db, text_id)
    if body.position >= len(paging.chunk(row["body"])):
        raise HTTPException(422, "Position is past the end of the text.")
    db.execute("UPDATE texts SET position = ? WHERE id = ?", (body.position, text_id))
    db.commit()
    return _summary(_get_text(db, text_id))


@app.get("/api/texts/{text_id}/page")
def get_page(
    text_id: int,
    db: Db,
    size: Annotated[int, Query(ge=50, le=2000)] = 300,
    page: Annotated[int | None, Query(ge=0)] = None,
    at: Annotated[int | None, Query(ge=0, description="Chunk index; returns the page containing it")] = None,
) -> dict:
    """One page of a text, split into segments with word statuses.

    Pass `page` for a page number, or `at` for the page containing a chunk. With neither,
    the page containing the saved position is returned.
    """
    if page is not None and at is not None:
        raise HTTPException(422, "Pass either page or at, not both.")
    row = _get_text(db, text_id)
    chunks = paging.chunk(row["body"])
    pages = paging.paginate(chunks, size)
    if page is None:
        page = paging.page_containing(pages, row["position"] if at is None else at)
    if page >= len(pages):
        raise HTTPException(404, "Page not found.")
    start, end = pages[page]

    # Rejoin chunks that belong to the same paragraph.
    paragraphs: list[list[str]] = []
    last = None
    for c in chunks[start:end]:
        if c.paragraph != last:
            paragraphs.append([])
            last = c.paragraph
        paragraphs[-1].append(c.text)
    segmented = [nlp.segment(" ".join(p)) for p in paragraphs]

    statuses = _statuses(db, {l for para in segmented for s in para for l in s.lemmas})
    return {
        "text_id": text_id,
        "title": row["title"],
        "size": size,
        "page": page,
        "page_count": len(pages),
        "start": start,
        "end": end,
        "paragraphs": [[_segment_out(s, statuses) for s in para] for para in segmented],
    }


def _statuses(db: sqlite3.Connection, lemmas: set[nlp.Lemma]) -> dict[nlp.Lemma, str]:
    if not lemmas:
        return {}
    found: dict[nlp.Lemma, str] = {}
    pairs = list(lemmas)
    for i in range(0, len(pairs), 400):  # stay under SQLite's bound-parameter limit
        batch = pairs[i : i + 400]
        placeholders = ",".join("(?, ?)" for _ in batch)
        rows = db.execute(
            f"SELECT lemma, pos, status FROM words WHERE kind = 'word' AND (lemma, pos) IN (VALUES {placeholders})",
            [v for l in batch for v in (l.lemma, l.pos)],
        ).fetchall()
        found.update({nlp.Lemma(r["lemma"], r["pos"]): r["status"] for r in rows})
    return found


def _segment_out(s: nlp.Segment, statuses: dict[nlp.Lemma, str]) -> dict:
    out: dict = {"text": s.text, "kind": s.kind}
    if s.kind == "word":
        lemmas = [{"lemma": l.lemma, "pos": l.pos, "status": statuses.get(l, "new")} for l in s.lemmas]
        out["lemmas"] = lemmas
        # A word is only as known as its least-known part.
        out["status"] = min((l["status"] for l in lemmas), key=STATUS_RANK.__getitem__)
    return out
