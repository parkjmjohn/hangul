import pytest

from app.nlp import Lemma, segment


def words(paragraph: str) -> dict[str, list[Lemma]]:
    return {s.text: s.lemmas for s in segment(paragraph) if s.kind == "word"}


@pytest.mark.parametrize(
    "sentence, surface, expected",
    [
        ("밥을 먹었습니다.", "먹었습니다", [Lemma("먹다", "verb")]),
        ("음악을 들었어요.", "들었어요", [Lemma("듣다", "verb")]),  # irregular ㄷ
        ("그것은 아름다웠다.", "아름다웠다", [Lemma("아름답다", "adjective")]),  # irregular ㅂ
        ("어제 공부했다.", "공부했다", [Lemma("공부하다", "verb")]),
        ("방이 깨끗하다.", "깨끗하다", [Lemma("깨끗하다", "adjective")]),
        ("밥을 먹었습니다.", "밥을", [Lemma("밥", "noun")]),
        ("어제 공부했다.", "어제", [Lemma("어제", "adverb")]),
    ],
)
def test_lemmas(sentence, surface, expected):
    assert words(sentence)[surface] == expected


def test_segments_rebuild_the_paragraph_exactly():
    paragraph = "“그날 아침 눈이 올 듯하더니,”  그는 1920년에 Seoul로 갔다… 끝."
    assert "".join(s.text for s in segment(paragraph)) == paragraph


def test_punctuation_is_split_off_words():
    segments = segment("“그날 아침,” 그는")
    assert [s.text for s in segments if s.kind == "word"] == ["그날", "아침", "그는"]


def test_proper_nouns_are_names():
    kinds = {s.text: s.kind for s in segment("김첨지는 서울에 갔다.")}
    assert kinds["김첨지는"] == "name"
    assert kinds["서울에"] == "name"


def test_numbers_latin_and_helper_verbs_are_not_vocabulary():
    found = words("1920년에 Seoul을 도와 주세요")
    assert "1920년에" not in found
    assert "도와" in found and "주세요" not in found


def test_empty_paragraph():
    assert segment("") == []
