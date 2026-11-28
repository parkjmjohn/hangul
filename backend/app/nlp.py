"""Split Korean text into display segments and find each word's dictionary form (lemma).

A segment is a run of the original text. Concatenating a paragraph's segments gives back
the paragraph exactly. Word segments carry the lemmas of the content words inside them;
everything else (spaces, punctuation, numbers, names, Latin text) is plain.
"""

import re
import threading
from dataclasses import dataclass, field
from functools import cache

from kiwipiepy import Kiwi

# Kiwi tag -> part of speech we track as vocabulary.
_VOCAB = {
    "NNG": "noun",
    "NP": "pronoun",
    "NR": "numeral",
    "MM": "determiner",
    "MAG": "adverb",
    "MAJ": "adverb",
    "IC": "interjection",
    "XR": "root",
}
_VERBAL = {"VV": "verb", "VA": "adjective"}
# Noun-like stem + 하/되/스럽... suffix forms one word: 공부 + 하 -> 공부하다.
_DERIVABLE = {"NNG", "NNB", "XR"}
_DERIVING_SUFFIX = {"XSV": "verb", "XSA": "adjective"}

_EOJEOL = re.compile(r"\S+")
_EDGES = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)


@dataclass(frozen=True)
class Lemma:
    lemma: str
    pos: str


@dataclass
class Segment:
    text: str
    kind: str = "plain"  # "word" | "name" | "plain"
    lemmas: list[Lemma] = field(default_factory=list)


_lock = threading.Lock()


@cache
def _kiwi() -> Kiwi:
    return Kiwi()


def _base(tag: str) -> str:
    # Kiwi marks irregular conjugation as e.g. "VV-I"; the base tag is what matters.
    return tag.split("-")[0]


def lemmas_of(morphemes: list) -> list[Lemma]:
    found: list[Lemma] = []
    i = 0
    while i < len(morphemes):
        form, tag = morphemes[i].form, _base(morphemes[i].tag)
        nxt = _base(morphemes[i + 1].tag) if i + 1 < len(morphemes) else None
        if tag in _DERIVABLE and nxt in _DERIVING_SUFFIX:
            found.append(Lemma(form + morphemes[i + 1].form + "다", _DERIVING_SUFFIX[nxt]))
            i += 2
            continue
        if tag in _VERBAL:
            found.append(Lemma(form + "다", _VERBAL[tag]))
        elif tag in _VOCAB:
            found.append(Lemma(form, _VOCAB[tag]))
        i += 1
    return list(dict.fromkeys(found))  # dedupe, keep order


def segment(paragraph: str) -> list[Segment]:
    with _lock:
        morphemes = _kiwi().tokenize(paragraph)

    segments: list[Segment] = []

    def plain(text: str) -> None:
        if not text:
            return
        if segments and segments[-1].kind == "plain":
            segments[-1].text += text
        else:
            segments.append(Segment(text))

    cursor = 0
    for match in _EOJEOL.finditer(paragraph):
        plain(paragraph[cursor : match.start()])
        lead, core, trail = _EDGES.match(match.group()).groups()
        plain(lead)
        if core:
            start = match.start() + len(lead)
            end = start + len(core)
            inside = [m for m in morphemes if start <= m.start < end]
            if any(_base(m.tag) == "NNP" for m in inside):
                segments.append(Segment(core, "name"))
            elif lemmas := lemmas_of(inside):
                segments.append(Segment(core, "word", lemmas))
            else:
                plain(core)
        plain(trail)
        cursor = match.end()
    plain(paragraph[cursor:])
    return segments
