"""Turning an intake's documents into text on the laptop (phase 7, P12; spec FR-80; plan D20, D21;
ADR-SDDC-18; tasks T151).

Each PDF, Word, PowerPoint and Excel file becomes Markdown, written beside the others in the send
folder as `<its name>.md`, by the pinned converter (MarkItDown), run as a separate uv tool. Then:
- its hidden content (T150) is added under its own heading, so the secret scan and the owner both
  see it;
- pictures inside an Office file are copied out as picture files;
- a PDF page with no text is noted, since the laptop cannot read a scanned page.
A file the converter cannot read stops the intake with the converter's reason.
"""
import shutil

import pytest
from office_files import W, full_pptx, full_xlsx, office_file, text_pdf

from sdd_cloud.intake_files import (CONVERTER, ConversionError, IntakeFile, convert,
                                    run_converter)


def stub_converter(output: str):
    def converter(source, target):
        target.write_text(output, encoding="utf-8")
    return converter


def intake_file(path, name, kind) -> IntakeFile:
    return IntakeFile(path, name, kind, path.stat().st_size)


def test_t151_the_converter_is_the_pinned_markitdown_run_as_a_uv_tool():
    assert CONVERTER[:3] == ("uv", "tool", "run")
    assert "markitdown[docx,pdf,pptx,xlsx]==0.1.10" in CONVERTER
    assert CONVERTER[-1] == "markitdown"


def test_t151_a_document_becomes_text_with_its_hidden_content_marked(tmp_path):
    document = (f"<w:document {W}><w:body><w:p><w:r><w:t>Synthetic scope.</w:t></w:r></w:p>"
                "<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>Hidden synthetic note</w:t></w:r></w:p>"
                "</w:body></w:document>")
    source = office_file(tmp_path / "in" / "scope.docx", "word", {
        "word/document.xml": document, "word/media/image1.png": "synthetic picture bytes"})
    out = tmp_path / "out"

    converted = convert(intake_file(source, "scope/scope.docx", "word"), out,
                        converter=stub_converter("Synthetic scope.\n"))

    assert converted.text == out / "scope" / "scope.docx.md"
    text = converted.text.read_text(encoding="utf-8")
    assert text.startswith("Synthetic scope.\n")
    assert "## Hidden content (listed by sdd-cloud on the laptop)" in text
    assert "- **hidden text** (the document): Hidden synthetic note" in text
    assert converted.pictures == ["scope/scope.docx.media/image1.png"]
    assert (out / "scope" / "scope.docx.media" / "image1.png").read_text() == "synthetic picture bytes"


def test_t151_a_pdf_page_with_no_text_is_noted(tmp_path):
    source = text_pdf(tmp_path / "brief.pdf", "Synthetic page text")

    converted = convert(intake_file(source, "brief.pdf", "pdf"), tmp_path / "out",
                        converter=stub_converter("Page one text\fPage two text\f \f"))

    assert converted.notes == ["page 3 has no text: it may be a scanned page, which only the cloud reads"]
    assert "## Notes from the laptop" in converted.text.read_text(encoding="utf-8")


def test_t151_a_pdf_with_no_text_at_all_is_noted(tmp_path):
    source = text_pdf(tmp_path / "scan.pdf", "")

    converted = convert(intake_file(source, "scan.pdf", "pdf"), tmp_path / "out", converter=stub_converter("\n"))

    assert converted.notes == ["no text found: it may be scanned, which only the cloud reads"]


def test_t151_a_converter_failure_says_why(tmp_path):
    source = office_file(tmp_path / "scope.docx", "word")

    def failing(source, target):
        raise ConversionError("the file could not be read: synthetic reason")

    with pytest.raises(ConversionError, match="synthetic reason"):
        convert(intake_file(source, "scope.docx", "word"), tmp_path / "out", converter=failing)


def test_t151_text_and_pictures_are_not_converted(tmp_path):
    source = tmp_path / "intent.md"
    source.write_text("# Intent\n")
    with pytest.raises(ValueError, match="only documents are converted"):
        convert(intake_file(source, "intent.md", "text"), tmp_path / "out", converter=stub_converter(""))


@pytest.mark.skipif(shutil.which("uv") is None, reason="the converter runs as a uv tool")
def test_t151_the_pinned_converter_reads_each_format(tmp_path):
    """ADR-SDDC-18's coverage check: one synthetic file of each format, through the real converter."""
    files = {
        "scope.docx": (office_file(tmp_path / "in" / "scope.docx", "word"), "word",
                       "Synthetic scope for a sample product."),
        "deck.pptx": (full_pptx(tmp_path / "in" / "deck.pptx", "Synthetic slide text"), "powerpoint",
                      "Synthetic slide text"),
        "numbers.xlsx": (full_xlsx(tmp_path / "in" / "numbers.xlsx", "Synthetic cell text"), "excel",
                         "Synthetic cell text"),
        "brief.pdf": (text_pdf(tmp_path / "in" / "brief.pdf", "Synthetic page text"), "pdf",
                      "Synthetic page text"),
    }
    for name, (path, kind, expected) in files.items():
        converted = convert(intake_file(path, name, kind), tmp_path / "out", converter=run_converter)
        assert expected in converted.text.read_text(encoding="utf-8"), name
