"""Hidden content in an intake's Office files (phase 7, P12; spec FR-80; tasks T150).

Before anything is sent, the laptop lists what a reader of the document would not see: hidden
sheets, rows and columns; hidden slides and speaker notes; comments, tracked changes and hidden
text. It reads the Office file's own XML with the standard library, after checking how large the
package unpacks to, so an archive built to flood the laptop is refused before it is read.
"""
from office_files import P, S, W, office_file

from sdd_cloud import intake_files
from sdd_cloud.intake_files import hidden_content, walk

R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def found(items) -> set[tuple[str, str, str]]:
    return {(item.what, item.where, item.text) for item in items}


def test_t150_word_hidden_text_tracked_changes_and_comments(tmp_path):
    document = (
        f"<w:document {W}><w:body>"
        "<w:p><w:r><w:t>Synthetic scope.</w:t></w:r></w:p>"
        "<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>Hidden synthetic note</w:t></w:r></w:p>"
        '<w:p><w:ins w:id="1" w:author="Sample Reviewer"><w:r><w:t>Inserted synthetic line</w:t></w:r></w:ins>'
        '<w:del w:id="2" w:author="Sample Reviewer"><w:r><w:delText>Deleted synthetic line</w:delText></w:r></w:del></w:p>'
        "</w:body></w:document>")
    comments = (f'<w:comments {W}><w:comment w:id="0" w:author="Sample Reviewer"><w:p><w:r>'
                "<w:t>Synthetic reviewer comment</w:t></w:r></w:p></w:comment></w:comments>")
    path = office_file(tmp_path / "scope.docx", "word",
                       {"word/document.xml": document, "word/comments.xml": comments})

    assert found(hidden_content(path, "word")) == {
        ("hidden text", "the document", "Hidden synthetic note"),
        ("tracked insertion", "the document", "Inserted synthetic line"),
        ("tracked deletion", "the document", "Deleted synthetic line"),
        ("comment", "the comments", "Synthetic reviewer comment"),
    }


def test_t150_powerpoint_hidden_slides_speaker_notes_and_comments(tmp_path):
    shape = "<p:cSld><p:spTree><p:sp><p:txBody><a:p {a}><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>"
    a = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    path = office_file(tmp_path / "deck.pptx", "powerpoint", {
        "ppt/slides/slide1.xml": f"<p:sld {P}>{shape.format(a=a, text='Shown synthetic slide')}</p:sld>",
        "ppt/slides/slide2.xml": f'<p:sld {P} show="0">{shape.format(a=a, text="Hidden synthetic slide")}</p:sld>',
        "ppt/notesSlides/notesSlide1.xml": f"<p:notes {P}>{shape.format(a=a, text='Synthetic speaker note')}</p:notes>",
        "ppt/comments/comment1.xml": f'<p:cmLst {P}><p:cm authorId="0"><p:text>Synthetic slide comment</p:text></p:cm></p:cmLst>',
    })

    assert found(hidden_content(path, "powerpoint")) == {
        ("hidden slide", "slide 2", "Hidden synthetic slide"),
        ("speaker notes", "notes page 1", "Synthetic speaker note"),
        ("comment", "comment list 1", "Synthetic slide comment"),
    }


def test_t150_excel_hidden_sheets_rows_columns_and_comments(tmp_path):
    workbook = (f"<workbook {S} {R}><sheets>"
                '<sheet name="Shown" sheetId="1" r:id="rId1"/>'
                '<sheet name="Synthetic plan" sheetId="2" state="hidden" r:id="rId2"/>'
                '<sheet name="Deep" sheetId="3" state="veryHidden" r:id="rId3"/>'
                "</sheets></workbook>")
    rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="worksheet" Target="worksheets/sheet2.xml"/>'
            '<Relationship Id="rId3" Type="worksheet" Target="/xl/worksheets/sheet3.xml"/>'
            "</Relationships>")
    sheet = (f'<worksheet {S}><cols><col min="2" max="3" hidden="1"/></cols><sheetData>'
             '<row r="1"/><row r="5" hidden="1"/></sheetData></worksheet>')
    comments = (f'<comments {S}><commentList><comment ref="A1" authorId="0"><text><r><t>Synthetic cell comment'
                "</t></r></text></comment></commentList></comments>")
    path = office_file(tmp_path / "numbers.xlsx", "excel", {
        "xl/workbook.xml": workbook, "xl/_rels/workbook.xml.rels": rels,
        "xl/worksheets/sheet1.xml": sheet, "xl/worksheets/sheet2.xml": f"<worksheet {S}/>",
        "xl/worksheets/sheet3.xml": f"<worksheet {S}/>", "xl/comments1.xml": comments,
    })

    assert found(hidden_content(path, "excel")) == {
        ("hidden sheet", "Synthetic plan", ""),
        ("hidden sheet", "Deep", "very hidden: only a macro or an editor shows it"),
        ("hidden row", "Shown, row 5", ""),
        ("hidden columns", "Shown, columns 2 to 3", ""),
        ("comment", "comment list 1", "Synthetic cell comment"),
    }


def test_t150_a_plain_file_has_no_hidden_content(tmp_path):
    for kind, name in (("word", "a.docx"), ("powerpoint", "b.pptx"), ("excel", "c.xlsx")):
        assert hidden_content(office_file(tmp_path / name, kind), kind) == []


def test_t150_a_package_that_unpacks_too_large_is_refused_before_it_is_read(tmp_path, monkeypatch):
    office_file(tmp_path / "scope.docx", "word", {"word/media/filler.xml": "<x>" + "synthetic " * 500 + "</x>"})
    monkeypatch.setattr(intake_files, "MAX_UNPACKED_BYTES", 2000)

    result = walk(tmp_path)

    assert result.files == []
    assert [refusal.name for refusal in result.refused] == ["scope.docx"]
    assert result.refused[0].reason.startswith("it unpacks to more than ")
    assert result.refused[0].reason.endswith(": save it again, or split it")
