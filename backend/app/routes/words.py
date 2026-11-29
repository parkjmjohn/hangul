"""Your words: their status (new, learning, known, ignored) and the sentences they were saved from."""

from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints

from .. import llm
from ..deps import Db
from .lookup import WordAt, sentence_of
from .texts import get_text_or_404

router = APIRouter(prefix="/api/words")

# A dictionary form. Spaces around it are trimmed first, so "  " counts as empty.
LemmaText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class ContextIn(WordAt):
    text_id: int


class Lemma(BaseModel):
    lemma: LemmaText
    pos: llm.Pos


class WordIn(Lemma):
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
        (body.lemma, body.pos, body.status, body.meaning, body.details and body.details.model_dump_json()),
    ).fetchone()
    if body.context:
        db.execute(
            "INSERT OR IGNORE INTO contexts (word_id, text_id, surface, sentence) VALUES (?, ?, ?, ?)",
            (row["id"], body.context.text_id, body.context.surface, sentence),
        )
    db.commit()
    return WordOut(**row)


class KnownIn(BaseModel):
    # A page of 800 words has at most a few thousand dictionary forms.
    words: list[Lemma] = Field(max_length=5000)


class KnownOut(BaseModel):
    marked: int  # how many words changed to known


@router.post("/known")
def mark_known(body: KnownIn, db: Db) -> KnownOut:
    """Finishing a page: words you didn't click become known. Only new (or unseen) words change."""
    before = db.total_changes
    db.executemany(
        """
        INSERT INTO words (kind, lemma, pos, status) VALUES ('word', ?, ?, 'known')
        ON CONFLICT (kind, lemma, pos) DO UPDATE SET status = 'known', updated_at = datetime('now')
        WHERE status = 'new'
        """,
        [(w.lemma, w.pos) for w in body.words],
    )
    db.commit()
    return KnownOut(marked=db.total_changes - before)
