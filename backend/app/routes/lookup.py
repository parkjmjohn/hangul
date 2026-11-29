"""Explaining a clicked word with Claude."""

from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import llm, paging
from ..deps import Claude, Db

router = APIRouter(prefix="/api/lookup")

# Context sent to Claude is capped, in case a "sentence" has no punctuation for pages.
MAX_CONTEXT_CHARS = 600


class WordAt(BaseModel):
    """A word as written, and where it sits in its paragraph."""

    surface: str = Field(min_length=1, max_length=100)
    paragraph: str = Field(min_length=1, max_length=50_000)
    offset: int = Field(ge=0)  # where `surface` starts in `paragraph`


def sentence_of(at: WordAt) -> str:
    """The sentence containing the word, trimmed around it if it's very long."""
    if not at.surface.strip():
        raise HTTPException(422, "The word is empty.")
    if at.paragraph[at.offset : at.offset + len(at.surface)] != at.surface:
        raise HTTPException(422, "The word isn't at that position in the paragraph.")
    start, end = paging.sentence_span(at.paragraph, at.offset)
    if end - start > MAX_CONTEXT_CHARS:
        half = (MAX_CONTEXT_CHARS - len(at.surface)) // 2
        start = max(start, at.offset - half)
        end = min(end, at.offset + len(at.surface) + half)
    return at.paragraph[start:end].strip()


class LookupIn(WordAt):
    hints: list[Annotated[str, Field(max_length=50)]] = Field(default=[], max_length=10)  # Kiwi's lemmas


@router.post("")
def lookup(body: LookupIn, db: Db, client: Claude) -> llm.Lookup:
    return llm.lookup(db, client, body.surface, sentence_of(body), body.hints)
