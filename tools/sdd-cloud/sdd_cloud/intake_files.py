"""An intake folder: the files it holds, each typed and checked on the laptop before anything is
sent (phase 7, package P12; spec FR-78 to FR-81, SC-16; tasks T149 to T152).

`sdd-cloud intake <folder>` takes every file in a folder and its subfolders. Each file is typed by
its first bytes as well as its name, so a renamed file cannot slip through: a program named
`screen.png` is still a program. Accepted kinds are text, picture, pdf, word, powerpoint and excel
(FR-79). Every other file is refused with its reason, and so is a folder over the size limits
(Q24). The caller sends nothing when anything is refused.

Hidden files (a name starting with ".", such as macOS's .DS_Store) are left out and listed, so the
start pack still accounts for every file (SC-16).
"""
from __future__ import annotations

import os
import re
import subprocess
import xml.etree.ElementTree as ElementTree
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

MAX_FILE_BYTES = 25 * 1024 * 1024    # Q24 (the owner, 19 Dec 2026: "Approve with proposals")
MAX_TOTAL_BYTES = 200 * 1024 * 1024  # Q24
# PROPOSAL (plan 20.5): an Office file of 25 MB may unpack to ten times that, as a large workbook does;
# a package built to flood the laptop unpacks to thousands of times its size, and is refused unread.
MAX_UNPACKED_BYTES = 10 * MAX_FILE_BYTES
MEGABYTE = 1024 * 1024
FOLDER = "(the folder)"   # the name a refusal of the whole folder is listed under

TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".yaml", ".yml", ".json", ".csv", ".html", ".htm", ".css"}
PICTURE_SUFFIXES = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp", ".svg": "svg"}
OFFICE_SUFFIXES = {".docx": "word", ".pptx": "powerpoint", ".xlsx": "excel"}
MACRO_SUFFIXES = {".docm", ".dotm", ".xlsm", ".xltm", ".xlam", ".pptm", ".potm", ".ppsm"}
OLDER_OFFICE_SUFFIXES = {".doc", ".dot", ".xls", ".xlt", ".ppt", ".pot", ".pps"}
ARCHIVE_SUFFIXES = {".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz"}
PROGRAM_SUFFIXES = {".exe", ".dll", ".so", ".dylib", ".bin", ".sh", ".bash", ".zsh", ".bat", ".cmd", ".ps1",
                    ".jar", ".msi", ".com", ".app", ".py", ".js", ".mjs"}

# Each Office kind's main part inside its package, and its name in messages.
OFFICE_MAIN_PARTS = {"word/document.xml": "word", "ppt/presentation.xml": "powerpoint", "xl/workbook.xml": "excel"}
OFFICE_NAMES = {"word": "Word", "powerpoint": "PowerPoint", "excel": "Excel"}

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"   # an older Office file, or a password-protected new one
MACHO_MAGIC = {b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"}
ARCHIVE_MAGIC = (b"\x1f\x8b", b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07", b"BZh", b"\xfd7zXZ\x00")

PROGRAM = "a program: it is not sent"
ARCHIVE = "an archive: unpack it and send its files instead"
MACROS = "a macro-enabled Office file: save it as .docx, .xlsx or .pptx without macros"
OLDER_OFFICE = "an older Office format (Q23: B): save it as .docx, .xlsx or .pptx"


@dataclass(frozen=True)
class IntakeFile:
    path: Path   # where it is on the laptop
    name: str    # its path inside the folder, with "/" between folders
    kind: str    # text, picture, pdf, word, powerpoint or excel
    size: int


@dataclass(frozen=True)
class Refusal:
    name: str
    reason: str


@dataclass
class Walk:
    files: list[IntakeFile] = field(default_factory=list)
    refused: list[Refusal] = field(default_factory=list)
    left_out: list[str] = field(default_factory=list)   # hidden files, not sent


def walk(folder: Path) -> Walk:
    """Every file in `folder` and its subfolders, typed, or refused with its reason (FR-78, FR-79)."""
    result, considered = Walk(), 0
    for path, name in folder_entries(Path(folder)):
        if any(part.startswith(".") for part in name.split("/")):
            result.left_out.append(name)
            continue
        if path.is_symlink():
            result.refused.append(Refusal(name, "a link: send the file itself"))
            continue
        size = path.stat().st_size
        considered += size
        kind, reason = classify(path, size)
        if reason:
            result.refused.append(Refusal(name, reason))
        else:
            result.files.append(IntakeFile(path, name, kind, size))
    result.refused.extend(folder_refusals(result, considered))
    return result


def folder_entries(folder: Path) -> list[tuple[Path, str]]:
    """Each file and each link under `folder`, sorted by its name inside the folder. Links to
    folders are listed too, never followed."""
    entries = []
    for top, folders, files in os.walk(folder, followlinks=False):
        linked = [name for name in folders if os.path.islink(os.path.join(top, name))]
        for name in files + linked:
            path = Path(top) / name
            entries.append((path, path.relative_to(folder).as_posix()))
    return sorted(entries, key=lambda entry: entry[1])


def folder_refusals(result: Walk, considered: int) -> list[Refusal]:
    if not result.files and not result.refused:
        return [Refusal(FOLDER, "it holds no files to send")]
    if considered > MAX_TOTAL_BYTES:
        return [Refusal(FOLDER, f"it holds {considered // MEGABYTE} MB in all; "
                                f"the limit is {MAX_TOTAL_BYTES // MEGABYTE} MB")]
    return []


def classify(path: Path, size: int) -> tuple[str | None, str | None]:
    """(kind, None) for an accepted file, or (None, reason) for a refused one."""
    if size > MAX_FILE_BYTES:
        return None, f"it is over {MAX_FILE_BYTES // MEGABYTE} MB ({size // MEGABYTE} MB)"
    suffix = path.suffix.lower()
    found = what_the_bytes_say(path)
    refusal = refused_by_name_or_bytes(suffix, found)
    if refusal:
        return None, refusal
    if suffix in OFFICE_SUFFIXES:
        return office_kind(path, suffix, found)
    if suffix == ".pdf":
        return pdf_kind(path, found)
    if suffix in PICTURE_SUFFIXES:
        return picture_kind(path, suffix, found)
    if suffix in TEXT_SUFFIXES:
        return text_kind(path, found)
    return None, f"not an accepted type ({suffix or 'no extension'})"


def refused_by_name_or_bytes(suffix: str, found: str | None) -> str | None:
    """The refusals that hold whatever else the file is: programs, macros, older Office formats and
    archives. A zip whose name is not an Office file's is an archive."""
    if found == "program" or suffix in PROGRAM_SUFFIXES:
        return PROGRAM
    if suffix in MACRO_SUFFIXES:
        return MACROS
    if suffix in OLDER_OFFICE_SUFFIXES:
        return OLDER_OFFICE
    if suffix in ARCHIVE_SUFFIXES or found == "archive" or (found == "zip" and suffix not in OFFICE_SUFFIXES):
        return ARCHIVE
    return None


def what_the_bytes_say(path: Path) -> str | None:
    """The kind a file's first bytes show, or None when they show no known binary kind."""
    with path.open("rb") as handle:
        head = handle.read(512)
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        return "zip"
    if head.startswith(OLE_MAGIC):
        return "ole"
    if head.startswith((b"MZ", b"\x7fELF", b"#!")) or head[:4] in MACHO_MAGIC:
        return "program"
    if head.startswith(ARCHIVE_MAGIC) or head[257:262] == b"ustar":
        return "archive"
    return None


def office_kind(path: Path, suffix: str, found: str | None) -> tuple[str | None, str | None]:
    expected = OFFICE_SUFFIXES[suffix]
    if found == "ole":
        return None, f"password-protected, or an older Office file renamed: remove the password, or save it again as {suffix}"
    if found != "zip":
        return None, f"its contents are not a {OFFICE_NAMES[expected]} file"
    with zipfile.ZipFile(path) as package:
        names = set(package.namelist())
        unpacked = sum(info.file_size for info in package.infolist())
    if unpacked > MAX_UNPACKED_BYTES:
        return None, f"it unpacks to more than {MAX_UNPACKED_BYTES // MEGABYTE} MB: save it again, or split it"
    if any(name.endswith("vbaProject.bin") for name in names):
        return None, f"it holds macros, as {MACROS}"
    actual = next((kind for part, kind in OFFICE_MAIN_PARTS.items() if part in names), None)
    if actual is None:
        return None, ARCHIVE
    if actual != expected:
        return None, f"it is a {OFFICE_NAMES[actual]} file, not what its name says ({suffix})"
    return actual, None


def pdf_kind(path: Path, found: str | None) -> tuple[str | None, str | None]:
    if found != "pdf":
        return None, "its contents are not a PDF"
    if b"/Encrypt" in path.read_bytes():
        return None, "password-protected: remove the password and send it again"
    return "pdf", None


def picture_kind(path: Path, suffix: str, found: str | None) -> tuple[str | None, str | None]:
    expected = PICTURE_SUFFIXES[suffix]
    if expected == "svg":
        text = utf8_text(path)
        return ("picture", None) if text is not None and "<svg" in text else (None, "its contents are not an SVG picture")
    if found != expected:
        return None, f"its contents are not a {expected.upper()} picture"
    return "picture", None


def text_kind(path: Path, found: str | None) -> tuple[str | None, str | None]:
    if found is not None:
        return None, f"not text: its contents are {found.upper() if found != 'zip' else 'an archive'}"
    if utf8_text(path) is None:
        return None, "not text: it is not UTF-8 text"
    return "text", None


def utf8_text(path: Path) -> str | None:
    """The file as UTF-8 text, or None when it is not text (it fails to decode, or holds a NUL)."""
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if "\x00" in text else text


# --- Hidden content (FR-80; tasks T150) ---------------------------------------------------------
# Read from the package's own XML with the standard library. Python's XML parser does not fetch
# external entities, and its expat refuses entity floods; the package's unpacked size is checked
# first (MAX_UNPACKED_BYTES), so a part cannot flood the laptop's memory.

WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
PRESENTATION = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
THREADED = "{http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments}"
RELATIONSHIP_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
PACKAGE_RELATIONSHIP = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
OFF = ("0", "false", "off")
ON = ("1", "true", "on")


@dataclass(frozen=True)
class HiddenItem:
    what: str        # e.g. "hidden sheet", "speaker notes", "tracked deletion"
    where: str       # e.g. "slide 2", "Plan, row 5", "the document"
    text: str = ""   # its words, when it has any


def hidden_content(path: Path, kind: str) -> list[HiddenItem]:
    """What a reader of the Office file would not see on the page (FR-80), in document order."""
    with zipfile.ZipFile(path) as package:
        parts = {name: package.read(name) for name in package.namelist() if name.endswith((".xml", ".rels"))}
    readers = {"word": word_hidden, "powerpoint": powerpoint_hidden, "excel": excel_hidden}
    return readers[kind](parts)


def parse(data: bytes | None):
    return None if data is None else ElementTree.fromstring(data)


def words(element, tag: str) -> str:
    return " ".join(piece.text.strip() for piece in element.iter(tag) if piece.text and piece.text.strip())


def part_number(name: str) -> int:
    digits = re.search(r"(\d+)\.xml$", name)
    return int(digits[1]) if digits else 0


def word_hidden(parts: dict[str, bytes]) -> list[HiddenItem]:
    items = []
    document = parse(parts.get("word/document.xml"))
    if document is not None:
        for run in document.iter(f"{WORD}r"):
            vanish = run.find(f"{WORD}rPr/{WORD}vanish")
            if vanish is not None and vanish.get(f"{WORD}val", "1") not in OFF:
                items.append(HiddenItem("hidden text", "the document", words(run, f"{WORD}t")))
        items += [HiddenItem("tracked insertion", "the document", words(change, f"{WORD}t"))
                  for change in document.iter(f"{WORD}ins")]
        items += [HiddenItem("tracked deletion", "the document", words(change, f"{WORD}delText"))
                  for change in document.iter(f"{WORD}del")]
    comments = parse(parts.get("word/comments.xml"))
    if comments is not None:
        items += [HiddenItem("comment", "the comments", words(comment, f"{WORD}t"))
                  for comment in comments.iter(f"{WORD}comment")]
    return items


def powerpoint_hidden(parts: dict[str, bytes]) -> list[HiddenItem]:
    items = []
    for name in sorted(parts, key=lambda part: (part.rsplit("/", 1)[0], part_number(part))):
        number = part_number(name)
        if re.fullmatch(r"ppt/slides/slide\d+\.xml", name):
            slide = parse(parts[name])
            if slide.get("show") in OFF:
                items.append(HiddenItem("hidden slide", f"slide {number}", words(slide, f"{DRAWING}t")))
        elif re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", name):
            notes = words(parse(parts[name]), f"{DRAWING}t")
            if notes:
                items.append(HiddenItem("speaker notes", f"notes page {number}", notes))
        elif re.fullmatch(r"ppt/comments/comment\d+\.xml", name):
            items += [HiddenItem("comment", f"comment list {number}", words(comment, f"{PRESENTATION}text"))
                      for comment in parse(parts[name]).iter(f"{PRESENTATION}cm")]
        elif re.fullmatch(r"ppt/comments/modernComment\w*\.xml", name):
            items.append(HiddenItem("comment", name.rsplit("/", 1)[1], words(parse(parts[name]), f"{DRAWING}t")))
    return items


def excel_hidden(parts: dict[str, bytes]) -> list[HiddenItem]:
    items = []
    workbook = parse(parts.get("xl/workbook.xml"))
    targets = sheet_parts(parts)
    for sheet in ([] if workbook is None else workbook.iter(f"{SHEET}sheet")):
        name, state = sheet.get("name", ""), sheet.get("state", "visible")
        if state == "hidden":
            items.append(HiddenItem("hidden sheet", name))
        elif state == "veryHidden":
            items.append(HiddenItem("hidden sheet", name, "very hidden: only a macro or an editor shows it"))
        items += hidden_rows_and_columns(name, parse(parts.get(targets.get(sheet.get(RELATIONSHIP_ID), ""))))
    for part in sorted(parts, key=part_number):
        if re.fullmatch(r"xl/comments\d+\.xml", part):
            items += [HiddenItem("comment", f"comment list {part_number(part)}", words(comment, f"{SHEET}t"))
                      for comment in parse(parts[part]).iter(f"{SHEET}comment")]
        elif re.fullmatch(r"xl/threadedComments/threadedComment\d+\.xml", part):
            items += [HiddenItem("comment", f"comment thread {part_number(part)}", words(comment, f"{THREADED}text"))
                      for comment in parse(parts[part]).iter(f"{THREADED}threadedComment")]
    return items


def sheet_parts(parts: dict[str, bytes]) -> dict[str, str]:
    """The workbook's relationship ids, each to its part's name inside the package."""
    relationships = parse(parts.get("xl/_rels/workbook.xml.rels"))
    if relationships is None:
        return {}
    found = {}
    for relationship in relationships.iter(PACKAGE_RELATIONSHIP):
        target = relationship.get("Target", "")
        found[relationship.get("Id")] = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
    return found


def hidden_rows_and_columns(sheet: str, worksheet) -> list[HiddenItem]:
    if worksheet is None:
        return []
    items = [HiddenItem("hidden row", f"{sheet}, row {row.get('r')}")
             for row in worksheet.iter(f"{SHEET}row") if row.get("hidden") in ON]
    items += [HiddenItem("hidden columns", f"{sheet}, columns {column.get('min')} to {column.get('max')}")
              for column in worksheet.iter(f"{SHEET}col") if column.get("hidden") in ON]
    return items


# --- Conversion (FR-80; plan D20, D21; ADR-SDDC-18; tasks T151) -----------------------------------

CONVERTER = ("uv", "tool", "run", "--quiet", "--python", "3.11",
             "--from", "markitdown[docx,pdf,pptx,xlsx]==0.1.10", "markitdown")   # ADR-SDDC-18
DOCUMENT_KINDS = ("pdf", "word", "powerpoint", "excel")
MEDIA_FOLDERS = ("word/media/", "ppt/media/", "xl/media/")


class ConversionError(Exception):
    """The converter could not read a file. Its message is the reason the intake gives."""


@dataclass(frozen=True)
class Converted:
    text: Path                 # the Markdown written for the file
    pictures: list[str]        # pictures copied out of it, by their names in the send folder
    hidden: list[HiddenItem]   # its hidden content, also written into the text
    notes: list[str]           # what the laptop could not read, such as a scanned page


def run_converter(source: Path, target: Path) -> None:
    """The pinned converter, as its own uv tool, so sdd-cloud's dependencies do not grow (D20)."""
    done = subprocess.run([*CONVERTER, str(source), "-o", str(target)], capture_output=True, text=True)
    if done.returncode != 0 or not target.is_file():
        said = (done.stderr.strip() or done.stdout.strip() or "no output").splitlines()[-1]
        raise ConversionError(f"the converter could not read it: {said[:200]}")


def convert(file: IntakeFile, out: Path, converter=run_converter) -> Converted:
    """Write `file` as Markdown under `out`, at its own name plus `.md`, with its hidden content
    and notes added, and copy out its pictures."""
    if file.kind not in DOCUMENT_KINDS:
        raise ValueError(f"{file.name}: only documents are converted, not {file.kind}")
    text = out / f"{file.name}.md"
    text.parent.mkdir(parents=True, exist_ok=True)
    converter(file.path, text)
    office = file.kind != "pdf"
    hidden = hidden_content(file.path, file.kind) if office else []
    pictures = copy_pictures(file, out) if office else []
    notes = [] if office else empty_pages(text.read_text(encoding="utf-8"))
    with text.open("a", encoding="utf-8") as written:
        written.write(marked_section(hidden, notes))
    return Converted(text, pictures, hidden, notes)


def copy_pictures(file: IntakeFile, out: Path) -> list[str]:
    folder, copied = f"{file.name}.media", []
    with zipfile.ZipFile(file.path) as package:
        for name in package.namelist():
            if name.startswith(MEDIA_FOLDERS) and not name.endswith("/"):
                target = out / folder / Path(name).name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(package.read(name))
                copied.append(f"{folder}/{Path(name).name}")
    return sorted(copied)


def empty_pages(text: str) -> list[str]:
    """The converter separates PDF pages with a form feed; a page with no text may be scanned."""
    if not text.strip():
        return ["no text found: it may be scanned, which only the cloud reads"]
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]   # the form feed after the last page
    return [f"page {number} has no text: it may be a scanned page, which only the cloud reads"
            for number, page in enumerate(pages, start=1) if not page.strip()]


def marked_section(hidden: list[HiddenItem], notes: list[str]) -> str:
    lines = []
    if hidden:
        lines += ["", "---", "", "## Hidden content (listed by sdd-cloud on the laptop)", ""]
        lines += [f"- **{item.what}** ({item.where})" + (f": {item.text}" if item.text else "") for item in hidden]
    if notes:
        lines += ["", "## Notes from the laptop", ""] + [f"- {note}" for note in notes]
    return "\n".join(lines) + ("\n" if lines else "")
