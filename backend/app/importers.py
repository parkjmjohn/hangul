"""Turn pasted text, .txt files and PDFs into a normalized body.

A normalized body is NFC Unicode with paragraphs separated by a blank line ("\\n\\n")
and no line breaks inside a paragraph.
"""

import codecs
import re
import unicodedata

import pymupdf

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARS = 2_000_000

_INVISIBLE = re.compile("[​‌‍⁠﻿­]")
_SPACES = re.compile(r"[ \t 　]+")
_PAGE_NUMBER = re.compile(r"^\s*[-–—]?\s*\d{1,4}\s*[-–—]?\s*$")
# A paragraph ending in one of these is probably complete, not continued on the next page.
_ENDS_SENTENCE = re.compile(r"[.!?…。”\"’'」』)\]]\s*$")
# Icon-font glyphs (e.g. page numbers drawn with a symbol font). Not readable text.
_PRIVATE_USE = re.compile("[\ue000-\uf8ff]")
# A letter followed by a hyphen at the end of a line: a word broken across lines.
_LINE_END_HYPHEN = re.compile(r"[^\W\d_][-‐]$")
# A header or footer must sit at the page edge on at least this many pages to be dropped.
_REPEATED_MIN_PAGES = 3
_REPEATED_MIN_SHARE = 0.2


class TextImportError(ValueError):
    """The input can't be turned into readable text. The message is shown to the user."""


def decode_txt(data: bytes) -> str:
    if b"\x00" in data and not data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        raise TextImportError("This doesn't look like a text file.")
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ["utf-16"]
    else:
        # cp949 is a superset of EUC-KR, the usual encoding of older Korean .txt files.
        encodings = ["utf-8-sig", "cp949"]
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise TextImportError("Couldn't read this file's text encoding. Save it as UTF-8 and try again.")


def _clean_line(line: str) -> str:
    return _SPACES.sub(" ", _INVISIBLE.sub("", line)).strip()


def normalize(text: str) -> str:
    """Normalize pasted or .txt text into the body format."""
    # NFC matters: macOS can produce decomposed Hangul (separate jamo) that won't match words.
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    groups: list[list[str]] = [[]]
    for line in (_clean_line(l) for l in text.split("\n")):
        if line:
            groups[-1].append(line)
        elif groups[-1]:
            groups.append([])
    groups = [g for g in groups if g]

    # Lines followed by another line in the same block. If most of them end a sentence,
    # each line is a paragraph (common in Korean .txt files). Otherwise the text was
    # hard-wrapped (e.g. Project Gutenberg) and blank lines separate paragraphs.
    inner = [line for g in groups for line in g[:-1]]
    wrapped = bool(inner) and sum(bool(_ENDS_SENTENCE.search(l)) for l in inner) < len(inner) / 2
    if wrapped:
        paragraphs = [" ".join(g) for g in groups]
    else:
        paragraphs = [line for g in groups for line in g]

    return _finish(paragraphs)


def extract_pdf(data: bytes) -> str:
    """Extract a PDF's text layer into the body format."""
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # PyMuPDF raises several unrelated types for bad input
        raise TextImportError("This file isn't a readable PDF.") from exc

    with doc:
        if doc.needs_pass:
            raise TextImportError("This PDF is password-protected. Remove the password and try again.")
        pages = [_page_blocks(page) for page in doc]

    repeated = _repeated_edges(pages)
    paragraphs: list[str] = []
    for blocks in pages:
        # Peel headers and footers off the top and bottom of the page.
        while blocks and _edge_key(blocks[0]) in repeated:
            blocks = blocks[1:]
        while blocks and _edge_key(blocks[-1]) in repeated:
            blocks = blocks[:-1]
        page_paragraphs = [_join_lines(lines) for lines in blocks]
        # A paragraph cut off by a page break continues as the next page's first block.
        if paragraphs and page_paragraphs and not _ENDS_SENTENCE.search(paragraphs[-1]):
            paragraphs[-1] = _join(paragraphs[-1], page_paragraphs.pop(0))
        paragraphs.extend(page_paragraphs)

    if not paragraphs:
        raise TextImportError(
            "This PDF has no text layer. It's probably a scan (pictures of pages), which isn't supported yet."
        )
    return _finish(paragraphs)


def _page_blocks(page: pymupdf.Page) -> list[list[str]]:
    """A page's text blocks, top to bottom, each as a list of cleaned lines."""
    blocks = []
    for block in page.get_text("blocks", sort=True):
        if block[6] != 0:  # 0 = text block, 1 = image
            continue
        text = _PRIVATE_USE.sub("", unicodedata.normalize("NFC", block[4]))
        lines = [_clean_line(l) for l in text.split("\n")]
        lines = [l for l in lines if l and not _PAGE_NUMBER.match(l)]
        if lines:
            blocks.append(lines)
    return blocks


def _edge_key(lines: list[str]) -> str:
    """Compare headers and footers ignoring numbers, so "Chapter 1 · 12" matches "Chapter 1 · 13"."""
    return re.sub(r"\d+", "#", " ".join(lines))


def _repeated_edges(pages: list[list[list[str]]]) -> set[str]:
    """Texts that appear as a page's first or last block on many pages: headers and footers."""
    counts: dict[str, int] = {}
    for blocks in pages:
        for key in {_edge_key(b) for b in (blocks[:1] + blocks[-1:])}:
            counts[key] = counts.get(key, 0) + 1
    needed = max(_REPEATED_MIN_PAGES, len(pages) * _REPEATED_MIN_SHARE)
    return {key for key, count in counts.items() if count >= needed}


def _join(left: str, right: str) -> str:
    """Join two pieces of a paragraph that were split by a line or page break."""
    if _LINE_END_HYPHEN.search(left):
        if right[:1].islower():
            return left[:-1] + right  # "in-" + "clined" -> "inclined"
        return left + right  # keep a real hyphen: "pre-" + "War" -> "pre-War"
    if left.endswith("—"):
        return left + right
    return left + " " + right


def _join_lines(lines: list[str]) -> str:
    paragraph = lines[0]
    for line in lines[1:]:
        paragraph = _join(paragraph, line)
    return paragraph


def _finish(paragraphs: list[str]) -> str:
    body = "\n\n".join(paragraphs)
    if not body:
        raise TextImportError("There's no text here.")
    if len(body) > MAX_TEXT_CHARS:
        raise TextImportError(f"This text is too long (limit {MAX_TEXT_CHARS:,} characters).")
    return body
