"""Split a body into chunks and pack chunks into pages.

Chunks are stable (they don't depend on page size), so a chunk index can be saved as the
reader's position and still be valid after the page size changes.
"""

import re
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache

CHUNK_MAX_WORDS = 100

# Sentence end: terminal punctuation, optionally followed by closing quotes/brackets.
_SENTENCE_END = re.compile(r"[.!?…。]+[”\"’'」』)\]]*(?=\s)")


@dataclass(frozen=True)
class Chunk:
    paragraph: int
    text: str
    words: int


def split_sentences(paragraph: str) -> list[str]:
    sentences, start = [], 0
    for match in _SENTENCE_END.finditer(paragraph):
        sentences.append(paragraph[start : match.end()].strip())
        start = match.end()
    sentences.append(paragraph[start:].strip())
    return [s for s in sentences if s]


def sentence_span(paragraph: str, offset: int) -> tuple[int, int]:
    """Start and end of the sentence containing the character at `offset`."""
    start = 0
    for match in _SENTENCE_END.finditer(paragraph):
        if offset < match.end():
            return start, match.end()
        start = match.end()
    return start, len(paragraph)


def _split_long(paragraph: str) -> list[str]:
    """Group sentences into pieces of at most CHUNK_MAX_WORDS words."""
    pieces: list[list[str]] = [[]]
    for sentence in split_sentences(paragraph):
        words = sentence.split()
        # A single sentence that's too long gets cut between words.
        for i in range(0, len(words), CHUNK_MAX_WORDS):
            part = words[i : i + CHUNK_MAX_WORDS]
            if len(pieces[-1]) + len(part) > CHUNK_MAX_WORDS and pieces[-1]:
                pieces.append([])
            pieces[-1].extend(part)
    return [" ".join(p) for p in pieces if p]


@lru_cache(maxsize=16)
def chunk(body: str) -> tuple[Chunk, ...]:
    chunks = []
    for index, paragraph in enumerate(body.split("\n\n")):
        count = len(paragraph.split())
        texts = [paragraph] if count <= CHUNK_MAX_WORDS else _split_long(paragraph)
        chunks.extend(Chunk(index, t, len(t.split())) for t in texts)
    return tuple(chunks)


def paginate(chunks: tuple[Chunk, ...], words_per_page: int) -> list[tuple[int, int]]:
    """Return (start, end) chunk ranges. A page always holds at least one chunk."""
    pages, start, count = [], 0, 0
    for i, c in enumerate(chunks):
        if i > start and count + c.words > words_per_page:
            pages.append((start, i))
            start, count = i, 0
        count += c.words
    if chunks:
        pages.append((start, len(chunks)))
    return pages


def page_containing(pages: list[tuple[int, int]], chunk_index: int) -> int:
    return max(0, bisect_right([start for start, _ in pages], chunk_index) - 1)
