import unicodedata

import pytest

from app.importers import TextImportError, decode_txt, extract_pdf, normalize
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
