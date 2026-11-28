from app import paging
from app.paging import Chunk, chunk, page_containing, paginate, split_sentences


def words(n: int, sentence_every: int = 10) -> str:
    """n words, with a sentence ending every `sentence_every` words."""
    return " ".join(f"말{i}." if (i + 1) % sentence_every == 0 else f"말{i}" for i in range(n))


def test_short_paragraphs_are_one_chunk_each():
    chunks = chunk("가 나.\n\n다 라 마.")
    assert [(c.paragraph, c.text, c.words) for c in chunks] == [(0, "가 나.", 2), (1, "다 라 마.", 3)]


def test_long_paragraph_splits_at_sentence_boundaries_without_losing_text():
    paragraph = words(250)
    chunks = chunk(paragraph)
    assert len(chunks) > 1
    assert all(c.words <= paging.CHUNK_MAX_WORDS for c in chunks)
    assert all(c.text.endswith(".") for c in chunks[:-1])
    assert " ".join(c.text for c in chunks).split() == paragraph.split()


def test_single_huge_sentence_is_cut_between_words():
    paragraph = " ".join(["단어"] * 230)
    chunks = chunk(paragraph)
    assert [c.words for c in chunks] == [100, 100, 30]


def test_sentence_split_keeps_closing_quotes():
    assert split_sentences("“가자.” 그가 말했다. 끝") == ["“가자.”", "그가 말했다.", "끝"]


def test_paginate_packs_up_to_page_size():
    chunks = tuple(Chunk(i, "x", 40) for i in range(5))
    assert paginate(chunks, 100) == [(0, 2), (2, 4), (4, 5)]


def test_oversized_chunk_gets_its_own_page():
    chunks = (Chunk(0, "x", 10), Chunk(1, "x", 90), Chunk(2, "x", 10))
    assert paginate(chunks, 50) == [(0, 1), (1, 2), (2, 3)]


def test_every_chunk_on_exactly_one_page():
    chunks = chunk("\n\n".join(words(n) for n in [5, 130, 40, 300, 1, 77]))
    for size in [50, 100, 300, 800]:
        pages = paginate(chunks, size)
        covered = [i for start, end in pages for i in range(start, end)]
        assert covered == list(range(len(chunks)))


def test_page_containing_survives_a_page_size_change():
    chunks = chunk("\n\n".join(words(30) for _ in range(40)))
    position = 17
    for size in [50, 100, 300, 800]:
        pages = paginate(chunks, size)
        start, end = pages[page_containing(pages, position)]
        assert start <= position < end


class TestSentenceSpan:
    PARAGRAPH = "비가 왔다. 그날은 비가 추적추적 내렸다! 끝"

    def span_text(self, offset):
        start, end = paging.sentence_span(self.PARAGRAPH, offset)
        return self.PARAGRAPH[start:end].strip()

    def test_first_sentence(self):
        assert self.span_text(0) == "비가 왔다."

    def test_middle_sentence(self):
        assert self.span_text(self.PARAGRAPH.index("추적")) == "그날은 비가 추적추적 내렸다!"

    def test_last_sentence_without_punctuation(self):
        assert self.span_text(len(self.PARAGRAPH) - 1) == "끝"
