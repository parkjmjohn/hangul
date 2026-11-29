import unicodedata

import pytest

from app.importers import TextImportError, _page_blocks, decode_txt, extract_pdf, normalize
from tests.conftest import make_pdf


class TestDecodeTxt:
    def test_utf8(self):
        assert decode_txt("안녕하세요".encode("utf-8")) == "안녕하세요"

    def test_utf8_with_bom(self):
        assert decode_txt("﻿안녕".encode("utf-8")) == "안녕"

    def test_cp949_fallback(self):
        assert decode_txt("운수 좋은 날".encode("cp949")) == "운수 좋은 날"

    def test_utf16_with_bom(self):
        assert decode_txt("봄봄".encode("utf-16")) == "봄봄"

    def test_binary_rejected(self):
        with pytest.raises(TextImportError, match="doesn't look like a text file"):
            decode_txt(b"\x89PNG\r\n\x1a\n\x00\x00\x00")


class TestNormalize:
    def test_line_per_paragraph(self):
        assert normalize("첫째 문장이다.\n둘째 문장이다.") == "첫째 문장이다.\n\n둘째 문장이다."

    def test_line_per_paragraph_with_section_breaks(self):
        text = "하나다.\n둘이다.\n\n셋이다.\n넷이다."
        assert normalize(text).split("\n\n") == ["하나다.", "둘이다.", "셋이다.", "넷이다."]

    def test_hard_wrapped_paragraphs_are_joined(self):
        text = "Once upon a time there\nlived a tiger in the\nmountains.\n\nThe end of\nthe story."
        assert normalize(text) == (
            "Once upon a time there lived a tiger in the mountains.\n\nThe end of the story."
        )

    def test_crlf_and_extra_spaces(self):
        assert normalize("가  나\t다\r\n\r\n라") == "가 나 다\n\n라"

    def test_decomposed_hangul_is_composed(self):
        decomposed = unicodedata.normalize("NFD", "한글")
        assert len(decomposed) > 2
        assert normalize(decomposed) == "한글"

    def test_invisible_characters_removed(self):
        assert normalize("한​글﻿") == "한글"

    @pytest.mark.parametrize("text", ["", "   ", "\n\n\n", "​"])
    def test_empty_rejected(self, text):
        with pytest.raises(TextImportError, match="no text"):
            normalize(text)

    def test_too_long_rejected(self, monkeypatch):
        monkeypatch.setattr("app.importers.MAX_TEXT_CHARS", 10)
        with pytest.raises(TextImportError, match="too long"):
            normalize("가" * 11)


class TestExtractPdf:
    def test_lines_in_a_block_are_joined(self):
        pdf = make_pdf(["그날 아침 눈이\n올 듯하더니 비가 내렸다.", "둘째 문단이다."])
        assert extract_pdf(pdf) == "그날 아침 눈이 올 듯하더니 비가 내렸다.\n\n둘째 문단이다."

    def test_paragraph_continued_across_pages_is_rejoined(self):
        pdf = make_pdf(["첫 문단은 다음 쪽으로"], ["이어진다.", "새 문단이다."])
        assert extract_pdf(pdf) == "첫 문단은 다음 쪽으로 이어진다.\n\n새 문단이다."

    def test_page_numbers_dropped(self):
        pdf = make_pdf(["본문이다.", "12"], ["- 13 -", "다음 본문이다."])
        assert extract_pdf(pdf) == "본문이다.\n\n다음 본문이다."

    def test_no_text_layer_rejected(self):
        with pytest.raises(TextImportError, match="no text layer"):
            extract_pdf(make_pdf([""]))

    def test_not_a_pdf_rejected(self):
        with pytest.raises(TextImportError, match="isn't a readable PDF"):
            extract_pdf(b"just some bytes")

    def test_password_protected_rejected(self):
        with pytest.raises(TextImportError, match="password-protected"):
            extract_pdf(make_pdf(["비밀이다."], encrypt=True))


# Distinct page texts without digits (digits are ignored when comparing headers).
LONG_STORY = [f"{n} 쪽 본문이다." for n in "첫째 둘째 셋째 넷째 다섯째 여섯째 일곱째 여덟째 아홉째 열째".split()]
STORY = LONG_STORY[:5]


class TestPdfHeadersAndFooters:
    def test_repeated_footer_dropped(self):
        pdf = make_pdf(*[[s, "Free eBooks at Example.com"] for s in STORY])
        assert extract_pdf(pdf) == "\n\n".join(STORY)

    def test_footer_with_changing_page_number_dropped(self):
        pdf = make_pdf(*[[f"운수 좋은 날 · {n + 10}", s] for n, s in enumerate(STORY)])
        assert extract_pdf(pdf) == "\n\n".join(STORY)

    def test_icon_font_characters_removed(self):
        # Test PDFs can't contain icon-font glyphs (the test font drops them), so fake the page
        # PyMuPDF would return. Block tuples are (x0, y0, x1, y1, text, block_no, block_type).
        class FakePage:
            def get_text(self, kind, sort):
                return [(0, 0, 0, 0, "본문이다.\n", 0, 0), (0, 0, 0, 0, "\uf647\nFree eBooks\n", 1, 0)]

        assert _page_blocks(FakePage()) == [["본문이다."], ["Free eBooks"]]

    def test_alternating_headers_dropped(self):
        headers = ["The Great Gatsby", "Free eBooks at Example.com"]
        pdf = make_pdf(*[[s, headers[n % 2]] for n, s in enumerate(LONG_STORY)])
        assert extract_pdf(pdf) == "\n\n".join(LONG_STORY)

    def test_repeated_text_mid_page_kept(self):
        pdf = make_pdf(*[[s, "그래서 말했다.", f"{s} 끝."] for s in STORY])
        assert extract_pdf(pdf).count("그래서 말했다.") == 5

    def test_short_pdf_keeps_its_last_lines(self):
        pdf = make_pdf(["첫 쪽이다.", "끝."], ["둘째 쪽이다.", "끝."])
        assert extract_pdf(pdf) == "첫 쪽이다.\n\n끝.\n\n둘째 쪽이다.\n\n끝."


class TestPdfLineJoining:
    @pytest.mark.parametrize(
        "block, expected",
        [
            ("I was in-\nclined to stay.", "I was inclined to stay."),
            ("the pre-\nWar years.", "the pre-War years."),
            ("unsought—\nfrequently.", "unsought—frequently."),
            ("서울-\n부산 기차다.", "서울-부산 기차다."),
            ("그날 아침\n비가 왔다.", "그날 아침 비가 왔다."),
        ],
    )
    def test_lines_joined(self, block, expected):
        assert extract_pdf(make_pdf([block])) == expected

    def test_hyphenated_word_rejoined_across_page_break_and_footer(self):
        pages = [["as my fa-", "Footer"], ["ther suggested.", "Footer"], ["More.", "Footer"]]
        assert extract_pdf(make_pdf(*pages)) == "as my father suggested.\n\nMore."
