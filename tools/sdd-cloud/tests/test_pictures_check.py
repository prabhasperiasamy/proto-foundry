"""The laptop picture check at the pr gate (spec NFR-14, FR-58, Q13; tasks T071, T072).

The owner accepted cloud pictures on 8 Dec 2026, with a laptop check at each pr gate. On the
laptop, on the feature's commit, `sdd-cloud pictures check F-NNN` runs the owner screenshot scripts
again, compares each picture the feature changed with the cloud's, writes a table and a side-by-side
sheet for each pair that differs into the feature's review folder, and leaves the worktree as it was.

No image library is used (implementation-notes.md T071): the module reads and writes PNG itself.
These tests make their pictures with their own small PNG writer, which applies each of the PNG
format's five row filters, so the module's reader is checked against an independent writer.
"""
import json
import os
import struct
import zlib

import pytest
from conftest import FIXTURES
from driver import FEATURE_ID
from gitrepo import git
from test_round_trip import CONFIG, feature_at_approved_spec

from sdd_cloud.pictures import PicturesRefused, check_pictures, compare, pictures_reminder
from sdd_cloud.png import Picture, read_png, write_png

WHITE, GREY, RED = (255, 255, 255), (250, 250, 250), (200, 0, 0)
PICTURES = "specs/001-probe-feature/evidence/after"
PACKAGE_JSON = {"name": "probe", "private": True, "scripts": {
    "test": "vitest run", "test:e2e:shots-after": "playwright test after", "test:e2e:shots-before": "playwright test before"}}


# An independent PNG writer -------------------------------------------------------------------

def paeth(left, up, up_left):
    estimate = left + up - up_left
    distances = (abs(estimate - left), abs(estimate - up), abs(estimate - up_left))
    return (left, up, up_left)[distances.index(min(distances))]


def filtered(kind, line, prior, step):
    """One row filtered with PNG filter `kind` (0 none, 1 sub, 2 up, 3 average, 4 paeth)."""
    out = bytearray()
    for i, value in enumerate(line):
        left = line[i - step] if i >= step else 0
        up_left = prior[i - step] if i >= step else 0
        predictor = (0, left, prior[i], (left + prior[i]) // 2, paeth(left, prior[i], up_left))[kind]
        out.append((value - predictor) & 255)
    return bytes(out)


def png_bytes(rows, alpha=False, kind=0):
    """A PNG of `rows` (lists of (r, g, b) tuples), 8 bits per channel, every row with filter `kind`."""
    step = 4 if alpha else 3
    width, raw, prior = len(rows[0]), bytearray(), bytes(len(rows[0]) * step)
    for row in rows:
        line = bytes(value for pixel in row for value in (pixel + (255,) if alpha else pixel))
        raw += bytes([kind]) + filtered(kind, line, prior, step)
        prior = line

    def chunk(name, body):
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))
    header = struct.pack(">IIBBBBB", width, len(rows), 8, 6 if alpha else 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")


def plain(width, height, colour=WHITE):
    return [[colour] * width for _ in range(height)]


def with_pixel(rows, x, y, colour):
    changed = [list(row) for row in rows]
    changed[y][x] = colour
    return changed


def picture_of(rows):
    return read_png(png_bytes(rows))


# Reading and writing PNG ---------------------------------------------------------------------

@pytest.mark.parametrize("kind", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("alpha", [False, True])
def test_nfr14_a_png_reads_back_its_pixels_whatever_the_row_filter(kind, alpha):
    rows = [[((x * 37 + y * 11) % 256, (x * 5) % 256, (y * 90) % 256) for x in range(7)] for y in range(5)]

    picture = read_png(png_bytes(rows, alpha, kind))

    assert (picture.width, picture.height) == (7, 5)
    assert picture.rows == [bytes(value for pixel in row for value in pixel) for row in rows]   # RGB; alpha dropped


def test_nfr14_a_png_the_module_writes_reads_back():
    picture = Picture(3, 2, [bytes([1, 2, 3] * 3), bytes([200, 100, 0] * 3)])

    assert read_png(write_png(picture)) == picture


def test_nfr14_a_png_the_module_cannot_read_is_refused():
    palette = png_bytes(plain(2, 2)).replace(struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0),
                                             struct.pack(">IIBBBBB", 2, 2, 8, 3, 0, 0, 0))
    with pytest.raises(ValueError, match="colour type 3"):
        read_png(palette)


# Comparing two pictures ----------------------------------------------------------------------

def test_nfr14_compare_counts_changes_and_where_the_changes_beyond_noise_are():
    cloud = plain(4, 3)
    laptop = with_pixel(with_pixel(cloud, 1, 1, GREY), 2, 2, RED)   # grey is within anti-aliasing noise

    result = compare(picture_of(laptop), picture_of(cloud))

    assert (result.laptop_size, result.cloud_size) == ("4x3", "4x3")
    assert result.changed_share == pytest.approx(2 / 12)
    assert result.beyond_noise_share == pytest.approx(1 / 12)
    assert result.box == (2, 2, 3, 3)
    assert result.differs


def test_nfr14_the_same_picture_does_not_differ():
    result = compare(picture_of(plain(4, 3)), picture_of(plain(4, 3)))

    assert (result.changed_share, result.beyond_noise_share, result.box, result.differs) == (0, 0, None, False)


def test_nfr14_the_area_only_one_picture_has_counts_as_changed():
    result = compare(picture_of(plain(4, 4)), picture_of(plain(4, 3)))

    assert (result.laptop_size, result.cloud_size) == ("4x4", "4x3")
    assert result.beyond_noise_share == pytest.approx(4 / 16)
    assert result.box == (0, 3, 4, 4)


def test_nfr14_the_sheet_shows_laptop_cloud_and_the_differences_in_red():
    laptop = with_pixel(plain(4, 3), 2, 2, RED)

    sheet = compare(picture_of(laptop), picture_of(plain(4, 3))).sheet()

    assert (sheet.width, sheet.height) == (12, 3)
    pixel = lambda x, y: tuple(sheet.rows[y][x * 3:x * 3 + 3])   # noqa: E731
    assert pixel(2, 2) == RED                 # the laptop's picture
    assert pixel(4 + 2, 2) == WHITE           # the cloud's picture
    assert pixel(8 + 2, 2) == (255, 0, 0)     # the difference, in red
    assert pixel(8 + 1, 1) != (255, 0, 0)     # no difference here


# The check on the laptop ---------------------------------------------------------------------

def feature_with_cloud_pictures(tmp_path):
    """F-900's worktree, committed and clean, with a package.json and two pictures from the cloud."""
    home, worktree = feature_at_approved_spec(tmp_path / "laptop")
    (worktree / "package.json").write_text(json.dumps(PACKAGE_JSON, indent=2) + "\n")
    (worktree / PICTURES).mkdir(parents=True)
    (worktree / PICTURES / "same.png").write_bytes(png_bytes(plain(6, 4)))
    (worktree / PICTURES / "moved.png").write_bytes(png_bytes(plain(6, 4)))
    git(worktree, "add", "-A")
    git(worktree, "commit", "-q", "-m", "the stage's work, with its pictures, as pulled from the cloud")
    return home, worktree


def laptop_run(tmp_path, exit_code=0):
    """The stub npm's settings: the laptop retakes same.png unchanged and moved.png with one red pixel."""
    folder = tmp_path / "laptop-pictures" / PICTURES
    folder.mkdir(parents=True)
    (folder / "same.png").write_bytes(png_bytes(plain(6, 4)))
    (folder / "moved.png").write_bytes(png_bytes(with_pixel(plain(6, 4), 3, 2, RED)))
    return {**os.environ, "PATH": f"{FIXTURES / 'stub-npm'}{os.pathsep}{os.environ['PATH']}",
            "SDD_STUB_NPM_LOG": str(tmp_path / "npm.log"), "SDD_STUB_NPM_PICTURES": str(tmp_path / "laptop-pictures"),
            "SDD_STUB_NPM_EXIT": str(exit_code)}


def test_nfr14_the_check_compares_each_picture_and_leaves_the_worktree_as_it_was(tmp_path):
    home, worktree = feature_with_cloud_pictures(tmp_path)
    cloud_moved = (worktree / PICTURES / "moved.png").read_bytes()
    environ = laptop_run(tmp_path)

    report = check_pictures(home, FEATURE_ID, CONFIG, environ=environ)

    assert (tmp_path / "npm.log").read_text().split() == ["test:e2e:shots-after", "test:e2e:shots-before"]
    review = home / ".sdd" / "review" / FEATURE_ID
    table = (review / "pictures-check.md").read_text()
    assert f"{PICTURES}/moved.png" in table and f"{PICTURES}/same.png" in table
    assert git(worktree, "rev-parse", "--short", "HEAD") in table   # the commit the pictures were taken on
    assert (review / "pictures-check" / PICTURES / "moved.png").is_file()
    assert not (review / "pictures-check" / PICTURES / "same.png").exists()   # a sheet only where they differ
    assert "1 of 2" in report
    assert git(worktree, "status", "--porcelain", "--untracked-files=all") == ""
    assert (worktree / PICTURES / "moved.png").read_bytes() == cloud_moved


def test_nfr14_the_check_runs_only_the_scripts_named(tmp_path):
    home, _ = feature_with_cloud_pictures(tmp_path)

    check_pictures(home, FEATURE_ID, CONFIG, scripts=["test:e2e:shots-after"], environ=laptop_run(tmp_path))

    assert (tmp_path / "npm.log").read_text().split() == ["test:e2e:shots-after"]


def test_nfr14_a_failed_script_compares_nothing_and_puts_the_worktree_back(tmp_path):
    home, worktree = feature_with_cloud_pictures(tmp_path)

    with pytest.raises(PicturesRefused, match="npm run test:e2e:shots-after failed"):
        check_pictures(home, FEATURE_ID, CONFIG, environ=laptop_run(tmp_path, exit_code=1))

    assert git(worktree, "status", "--porcelain", "--untracked-files=all") == ""
    assert not (home / ".sdd" / "review" / FEATURE_ID / "pictures-check.md").exists()


def test_nfr14_the_check_refuses_while_the_cloud_holds_the_feature(tmp_path):
    home, _ = feature_with_cloud_pictures(tmp_path)
    copy = home / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json"
    copy.parent.mkdir(parents=True)
    copy.write_text("{}")

    with pytest.raises(PicturesRefused, match=f"sdd-cloud pull {FEATURE_ID}"):
        check_pictures(home, FEATURE_ID, CONFIG, environ=laptop_run(tmp_path))


def test_nfr14_the_check_refuses_uncommitted_changes_it_could_not_put_back(tmp_path):
    home, worktree = feature_with_cloud_pictures(tmp_path)
    (worktree / "package.json").write_text("{}\n")

    with pytest.raises(PicturesRefused, match="uncommitted"):
        check_pictures(home, FEATURE_ID, CONFIG, environ=laptop_run(tmp_path))

    assert not (tmp_path / "npm.log").exists()


def test_t036_a_folder_that_is_no_longer_a_worktree_is_refused_and_nothing_runs(tmp_path):
    # T036 finding 5: after F-021 was merged, its folder was left without its own git worktree, so
    # git fell through to the main checkout around it and the clean-up failed on "pathspec '.'".
    home, worktree = feature_with_cloud_pictures(tmp_path)
    git(home, "worktree", "remove", "--force", str(worktree))
    (worktree / "test-results").mkdir(parents=True)          # what an ignored folder leaves behind
    (worktree / "test-results" / "last-run.json").write_text("{}\n")
    main_before = git(home, "status", "--porcelain", "--untracked-files=all", "--ignored")

    with pytest.raises(PicturesRefused, match="no longer a git worktree"):
        check_pictures(home, FEATURE_ID, CONFIG, environ=laptop_run(tmp_path))

    assert not (tmp_path / "npm.log").exists()
    assert git(home, "status", "--porcelain", "--untracked-files=all", "--ignored") == main_before


def test_nfr14_a_feature_that_changes_no_picture_has_nothing_to_check(tmp_path):
    home, worktree = feature_at_approved_spec(tmp_path / "laptop")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-q", "-m", "the spec")

    assert "changes no picture" in check_pictures(home, FEATURE_ID, CONFIG, environ=laptop_run(tmp_path))
    assert not (tmp_path / "npm.log").exists()


# The reminder in pull ------------------------------------------------------------------------

def test_nfr14_pull_reminds_at_the_pr_gate_of_a_feature_that_changes_pictures(tmp_path):
    _, worktree = feature_with_cloud_pictures(tmp_path)

    reminder = pictures_reminder({"status": "awaiting", "detail": "pr"}, worktree, CONFIG.base_branch, FEATURE_ID)

    assert f"sdd-cloud pictures check {FEATURE_ID}" in reminder
    assert pictures_reminder({"status": "awaiting", "detail": "plan"}, worktree, CONFIG.base_branch, FEATURE_ID) is None


def test_nfr14_no_reminder_for_a_feature_that_changes_no_picture(tmp_path):
    _, worktree = feature_at_approved_spec(tmp_path / "laptop")

    assert pictures_reminder({"status": "awaiting", "detail": "pr"}, worktree, CONFIG.base_branch, FEATURE_ID) is None
