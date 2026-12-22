"""`sdd-cloud intake <folder>`: the checks, the index and the send (phase 7, P12; spec FR-78, FR-81,
FR-66, SC-16; tasks T152).

An intake folder is sent only when every check passes, and a refusal names every reason:
- every file is accepted (the walk, T149) and every document converts (T151);
- the folder has a cover file, `intent.md`, at its top, holding the attestation line (Q16: A), which
  covers every file in the folder;
- gitleaks finds nothing in any text or converted text, hidden content included.
Then the cover goes up as `intent.md`, as a single intent file does, and every other file, each
document's text, the pictures copied out of documents and an index go up under `intent/`.
"""
import hashlib
import json
import shutil

import pytest
from office_files import PNG, W, office_file
from test_intake import INTENT, fake_secret_line, sent_nothing
from test_round_trip import CONFIG

from driver import make_sdd_home
from sdd_cloud import intake_files
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, intake
from sdd_cloud.dispatch import queue_entries
from sdd_cloud.layout import input_folder
from sdd_cloud.lease import read_lease

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")


@pytest.fixture(autouse=True)
def stub_converter(monkeypatch):
    """The converter's work is T151's; here each document's text is its name, made in the test."""
    def converter(source, target):
        target.write_text(f"Synthetic text of {source.name}.\n", encoding="utf-8")
    monkeypatch.setattr(intake_files, "run_converter", converter)


def intake_folder(tmp_path, comment="Synthetic reviewer comment"):
    folder = tmp_path / "intake"
    folder.mkdir()
    (folder / "intent.md").write_text(INTENT)
    comments = (f'<w:comments {W}><w:comment w:id="0" w:author="Sample Reviewer"><w:p><w:r>'
                f"<w:t>{comment}</w:t></w:r></w:p></w:comment></w:comments>")
    office_file(folder / "scope" / "scope.docx", "word",
                {"word/comments.xml": comments, "word/media/image1.png": "synthetic picture bytes"})
    (folder / "design").mkdir()
    (folder / "design" / "home.png").write_bytes(PNG)
    (folder / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    return folder


def sent_inputs(store):
    (intake_id,) = [entry["feature"] for _, _, entry in queue_entries(store)]
    folder = input_folder(intake_id, read_lease(store, intake_id).data["run_id"])
    return folder, json.loads(store.read(f"{folder}/manifest.json")[0])


def test_t152_a_folder_goes_up_with_its_cover_texts_pictures_and_index(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    folder = intake_folder(tmp_path)

    report = intake(home, folder, CONFIG, store, runner=None)

    prefix, inputs = sent_inputs(store)
    assert sorted(inputs["files"]) == [
        "intent.md", "intent/design/home.png", "intent/index.json", "intent/scope/scope.docx",
        "intent/scope/scope.docx.md", "intent/scope/scope.docx.media/image1.png", "repo.bundle"]
    assert store.read(f"{prefix}/intent.md")[0] == (folder / "intent.md").read_bytes()
    text = store.read(f"{prefix}/intent/scope/scope.docx.md")[0].decode()
    assert text.startswith("Synthetic text of scope.docx.")
    assert "- **comment** (the comments): Synthetic reviewer comment" in text

    index = json.loads(store.read(f"{prefix}/intent/index.json")[0])
    by_name = {entry["name"]: entry for entry in index["files"]}
    assert index["cover"] == "intent.md" and index["left_out"] == [".DS_Store"]
    assert set(by_name) == {"intent.md", "design/home.png", "scope/scope.docx"}
    docx = by_name["scope/scope.docx"]
    assert docx["kind"] == "word" and docx["text"] == "scope/scope.docx.md"
    assert docx["sha256"] == hashlib.sha256((folder / "scope" / "scope.docx").read_bytes()).hexdigest()
    assert docx["pictures"] == ["scope/scope.docx.media/image1.png"]
    assert docx["hidden"] == [{"what": "comment", "where": "the comments", "text": "Synthetic reviewer comment"}]
    assert by_name["design/home.png"]["text"] is None
    assert by_name["intent.md"]["text"] == "intent.md"
    assert "3 files" in report and "1 document turned into text" in report and "1 left out" in report


def test_t152_a_folder_without_a_cover_file_is_refused(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    folder = intake_folder(tmp_path)
    (folder / "intent.md").rename(folder / "readme.md")

    with pytest.raises(CliRefusal, match="no intent.md at its top"):
        intake(home, folder, CONFIG, store, runner=None)
    assert sent_nothing(store)


def test_t152_the_cover_needs_the_attestation_line(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    folder = intake_folder(tmp_path)
    (folder / "intent.md").write_text("# Intent\n\nA synthetic probe product.\n")

    with pytest.raises(CliRefusal, match="no attestation line"):
        intake(home, folder, CONFIG, store, runner=None)
    assert sent_nothing(store)


def test_t152_a_secret_in_a_documents_hidden_comment_is_found_and_not_printed(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    secret_line = fake_secret_line().strip()
    folder = intake_folder(tmp_path, comment=secret_line)

    with pytest.raises(CliRefusal) as refused:
        intake(home, folder, CONFIG, store, runner=None)

    assert "the secret scan found generic-api-key in scope/scope.docx.md at line" in str(refused.value)
    assert secret_line.split('"')[1] not in str(refused.value)
    assert sent_nothing(store)


def test_t152_every_refused_file_is_named_and_nothing_is_sent(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    folder = intake_folder(tmp_path)
    (folder / "old.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 24)
    (folder / "tool.exe").write_bytes(b"MZ" + b"\x00" * 24)

    with pytest.raises(CliRefusal) as refused:
        intake(home, folder, CONFIG, store, runner=None)

    assert "- old.doc: an older Office format" in str(refused.value)
    assert "- tool.exe: a program" in str(refused.value)
    assert sent_nothing(store)


def test_t152_a_document_the_converter_cannot_read_is_refused(tmp_path, monkeypatch):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")

    def failing(source, target):
        raise intake_files.ConversionError("the converter could not read it: synthetic reason")
    monkeypatch.setattr(intake_files, "run_converter", failing)

    with pytest.raises(CliRefusal, match="scope/scope.docx: the converter could not read it: synthetic reason"):
        intake(home, intake_folder(tmp_path), CONFIG, store, runner=None)
    assert sent_nothing(store)


def test_t152_a_single_intent_file_still_goes_up_alone(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    intent = tmp_path / "my-intent.md"
    intent.write_text(INTENT)

    intake(home, intent, CONFIG, store, runner=None)

    assert sorted(sent_inputs(store)[1]["files"]) == ["intent.md", "repo.bundle"]
