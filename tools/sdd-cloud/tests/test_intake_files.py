"""The walk over an intake folder (phase 7, P12; spec FR-78, FR-79, SC-16; tasks T149).

`sdd-cloud intake <folder>` takes every file in a folder and its subfolders. Each file is typed by
its first bytes as well as its name, so a renamed file cannot slip through. A file that is not
accepted is refused with its reason; so is a folder over the size limits (Q24: 25 MB a file,
200 MB in all). The caller sends nothing when anything is refused (T152).
"""
import zipfile

from office_files import JPEG, OLE, PDF, PNG, PROGRAM, SVG, WEBP, office_file

from sdd_cloud.intake_files import MAX_FILE_BYTES, MAX_TOTAL_BYTES, walk


def reasons(result) -> dict[str, str]:
    return {refusal.name: refusal.reason for refusal in result.refused}


def test_t149_every_accepted_file_is_typed_by_its_bytes_and_its_name(tmp_path):
    (tmp_path / "intent.md").write_text("# Intent\nSynthetic.\n")
    (tmp_path / "scope" / "nfr.yaml").parent.mkdir()
    (tmp_path / "scope" / "nfr.yaml").write_text("speed: synthetic\n")
    (tmp_path / "scope" / "data.json").write_text('{"synthetic": true}\n')
    (tmp_path / "scope" / "rows.csv").write_text("a,b\n1,2\n")
    (tmp_path / "design" / "screens").mkdir(parents=True)
    (tmp_path / "design" / "screens" / "home.html").write_text("<html><body>Home</body></html>\n")
    (tmp_path / "design" / "theme.css").write_text(":root { --brand: #123456; }\n")
    (tmp_path / "design" / "screens" / "home.png").write_bytes(PNG)
    (tmp_path / "design" / "screens" / "list.jpg").write_bytes(JPEG)
    (tmp_path / "design" / "screens" / "card.webp").write_bytes(WEBP)
    (tmp_path / "design" / "logo.svg").write_bytes(SVG)
    (tmp_path / "scope" / "brief.pdf").write_bytes(PDF)
    office_file(tmp_path / "scope" / "scope.docx", "word")
    office_file(tmp_path / "scope" / "deck.pptx", "powerpoint")
    office_file(tmp_path / "scope" / "numbers.xlsx", "excel")

    result = walk(tmp_path)

    assert result.refused == []
    kinds = {item.name: item.kind for item in result.files}
    assert kinds == {
        "intent.md": "text", "scope/nfr.yaml": "text", "scope/data.json": "text", "scope/rows.csv": "text",
        "design/screens/home.html": "text", "design/theme.css": "text",
        "design/screens/home.png": "picture", "design/screens/list.jpg": "picture",
        "design/screens/card.webp": "picture", "design/logo.svg": "picture",
        "scope/brief.pdf": "pdf", "scope/scope.docx": "word", "scope/deck.pptx": "powerpoint",
        "scope/numbers.xlsx": "excel",
    }
    assert [item.name for item in result.files] == sorted(kinds)


def test_t149_a_renamed_file_is_caught_by_its_bytes(tmp_path):
    (tmp_path / "screen.png").write_bytes(PROGRAM)
    with zipfile.ZipFile(tmp_path / "brief.pdf", "w") as archive:
        archive.writestr("notes.txt", "synthetic")
    (tmp_path / "notes.txt").write_bytes(PNG)
    office_file(tmp_path / "deck.docx", "powerpoint")

    found = reasons(walk(tmp_path))

    assert "a program" in found["screen.png"]
    assert "an archive" in found["brief.pdf"]
    assert "not text" in found["notes.txt"]
    assert "a PowerPoint file" in found["deck.docx"]


def test_t149_each_refused_kind_says_why(tmp_path):
    office_file(tmp_path / "macro.docm", "word")
    office_file(tmp_path / "hidden-macro.xlsx", "excel", {"xl/vbaProject.bin": "synthetic"})
    (tmp_path / "old.doc").write_bytes(OLE)
    (tmp_path / "locked.docx").write_bytes(OLE)
    (tmp_path / "locked.pdf").write_bytes(PDF.replace(b"trailer <<", b"trailer << /Encrypt 2 0 R"))
    with zipfile.ZipFile(tmp_path / "bundle.zip", "w") as archive:
        archive.writestr("notes.txt", "synthetic")
    (tmp_path / "tool.exe").write_bytes(PROGRAM)
    (tmp_path / "run.sh").write_text("#!/bin/sh\necho synthetic\n")
    (tmp_path / "notes.xyz").write_text("synthetic\n")
    (tmp_path / "link.md").symlink_to(tmp_path / "notes.xyz")

    found = reasons(walk(tmp_path))

    assert "macro" in found["macro.docm"]
    assert "macro" in found["hidden-macro.xlsx"]
    assert "save it as .docx, .xlsx or .pptx" in found["old.doc"]
    assert "password" in found["locked.docx"]
    assert "password" in found["locked.pdf"]
    assert "an archive" in found["bundle.zip"]
    assert "a program" in found["tool.exe"]
    assert "a program" in found["run.sh"]
    assert "not an accepted type" in found["notes.xyz"]
    assert "a link" in found["link.md"]


def test_t149_the_size_limits_hold_for_a_file_and_for_the_folder(tmp_path):
    assert (MAX_FILE_BYTES, MAX_TOTAL_BYTES) == (25 * 1024 * 1024, 200 * 1024 * 1024)
    big = tmp_path / "one" / "big.png"
    big.parent.mkdir()
    big.write_bytes(PNG)
    with big.open("r+b") as picture:
        picture.truncate(MAX_FILE_BYTES + 1)
    assert "over 25 MB" in reasons(walk(tmp_path / "one"))["big.png"]

    many = tmp_path / "many"
    many.mkdir()
    for number in range(9):
        path = many / f"screen-{number}.png"
        path.write_bytes(PNG)
        with path.open("r+b") as picture:
            picture.truncate(24 * 1024 * 1024)
    result = walk(many)
    assert [refusal.reason for refusal in result.refused if refusal.name == "(the folder)"] == [
        "it holds 216 MB in all; the limit is 200 MB"]


def test_t149_hidden_files_are_left_out_and_listed_and_an_empty_folder_is_refused(tmp_path):
    (tmp_path / "intent.md").write_text("# Intent\n")
    (tmp_path / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    (tmp_path / ".notes").mkdir()
    (tmp_path / ".notes" / "draft.md").write_text("synthetic\n")

    result = walk(tmp_path)

    assert [item.name for item in result.files] == ["intent.md"]
    assert result.left_out == [".DS_Store", ".notes/draft.md"]
    assert result.refused == []

    empty = tmp_path / "empty"
    empty.mkdir()
    assert reasons(walk(empty)) == {"(the folder)": "it holds no files to send"}
