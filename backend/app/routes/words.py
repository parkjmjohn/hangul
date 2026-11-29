"""Your words: their status (new, learning, known, ignored) and the sentences they were saved from."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import llm
from ..deps import Db
from .lookup import WordAt, sentence_of
from .texts import get_text_or_404

router = APIRouter(prefix="/api/words")


class ContextIn(WordAt):
    text_id: int


class WordIn(BaseModel):
    lemma: str = Field(min_length=1, max_length=50)
    pos: llm.Pos
    status: Literal["new", "learning", "known", "ignored"]
    meaning: str | None = Field(default=None, max_length=500)
    details: llm.Lookup | None = None  # Claude's explanation, stored when saving
    context: ContextIn | None = None  # the sentence it was saved from


class WordOut(BaseModel):
    id: int
    lemma: str
    pos: str
    status: str
    meaning: str | None


@router.put("")
def put_word(body: WordIn, db: Db) -> WordOut:
    """Create the word, or update its status. Meaning and details are kept unless new ones are sent."""
    lemma = body.lemma.strip()
    if not lemma:
        raise HTTPException(422, "The word is empty.")
    sentence = None
    if body.context:
        get_text_or_404(db, body.context.text_id)
        sentence = sentence_of(body.context)

    row = db.execute(
        """
        INSERT INTO words (kind, lemma, pos, status, meaning, details) VALUES ('word', ?, ?, ?, ?, ?)
        ON CONFLICT (kind, lemma, pos) DO UPDATE SET
            status = excluded.status,
            meaning = COALESCE(excluded.meaning, meaning),
            details = COALESCE(excluded.details, details),
            updated_at = datetime('now')
        RETURNING id, lemma, pos, status, meaning
        """,
        (lemma, body.pos, body.status, body.meaning, body.details and body.details.model_dump_json()),
    ).fetchone()
    if body.context:
        db.execute(
            "INSERT OR IGNORE INTO contexts (word_id, text_id, surface, sentence) VALUES (?, ?, ?, ?)",
            (row["id"], body.context.text_id, body.context.surface, sentence),
        )
    db.commit()
    return WordOut(**row)
