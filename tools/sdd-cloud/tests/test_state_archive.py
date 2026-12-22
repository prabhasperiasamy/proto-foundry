"""Tests for the state archive: the driver state and git-ignored worktree files that travel with a
run (spec FR-16, FR-17; plan section 5.3; tasks T006)."""
import io
import json
import tarfile

import pytest

from sdd_cloud.state_archive import ArchiveError, FeatureState, pack_state, unpack_state

FEATURE_ID = "F-900"
KEEP = [".specify/feature.json", ".specify/workflows/runs/", ".sdd-verify/"]


def make_driver_folders(root):
    """The .sdd folder and feature worktree the driver keeps, with one file of each kind."""
    sdd = root / ".sdd"
    worktree = sdd / "worktrees" / FEATURE_ID
    (sdd / "state").mkdir(parents=True)
    (sdd / "state" / f"{FEATURE_ID}.json").write_text(json.dumps(
        {"id": FEATURE_ID, "worktree": str(worktree), "run_id": "run1"}))
    (sdd / "state" / "C-0.json").write_text(json.dumps({"id": "C-0", "closed": True}))
    (sdd / "approvals" / FEATURE_ID / "_history").mkdir(parents=True)
    (sdd / "approvals" / FEATURE_ID / "spec.json").write_text('{"decision": "approved"}')
    (sdd / "approvals" / FEATURE_ID / "spec.approved.md").write_text("approved spec copy\n")
    (sdd / "approvals" / FEATURE_ID / "_history" / "spec-1.json").write_text("{}")
    (sdd / "review" / FEATURE_ID).mkdir(parents=True)
    (sdd / "review" / FEATURE_ID / "spec.md").write_text("review pack\n")
    (sdd / "review" / FEATURE_ID / ".pending-plan").write_text("")
    (worktree / ".specify" / "workflows" / "runs" / "run1").mkdir(parents=True)
    (worktree / ".specify" / "feature.json").write_text('{"feature_directory": "specs/900-probe"}')
    (worktree / ".specify" / "workflows" / "runs" / "run1" / "state.json").write_bytes(b'{"status": "failed"}\n')
    (worktree / ".sdd-verify").mkdir()
    (worktree / ".sdd-verify" / "verify.exit").write_bytes(b"0\n")
    return worktree


def member_names(archive):
    with tarfile.open(archive) as tar:
        return sorted(tar.getnames())


def test_fr16_packs_the_feature_state_for_the_job(tmp_path):
    laptop = tmp_path / "laptop"
    make_driver_folders(laptop)

    pack_state(FeatureState(laptop, FEATURE_ID, KEEP), tmp_path / "state.tar.gz", "to_job")

    names = member_names(tmp_path / "state.tar.gz")
    assert "state/F-900.json" in names
    assert "context/C-0.json" in names
    assert "approvals/F-900/spec.approved.md" in names
    assert "approvals/F-900/_history/spec-1.json" in names
    assert "review/F-900/.pending-plan" in names
    assert "worktree/.specify/feature.json" in names
    assert "worktree/.specify/workflows/runs/run1/state.json" in names
    assert "worktree/.sdd-verify/verify.exit" in names


def test_fr16_context_state_goes_to_the_job_but_never_back_to_the_laptop(tmp_path):
    job = tmp_path / "job"
    make_driver_folders(job)
    (job / ".sdd" / "state" / "C-0.json").write_text('{"id": "C-0", "changed": "in the job"}')
    laptop = tmp_path / "laptop"
    make_driver_folders(laptop)

    pack_state(FeatureState(job, FEATURE_ID, KEEP), tmp_path / "out.tar.gz", "to_laptop")
    unpack_state(tmp_path / "out.tar.gz", FeatureState(laptop, FEATURE_ID, KEEP), "to_laptop")

    assert not any(name.startswith("context/") for name in member_names(tmp_path / "out.tar.gz"))
    assert json.loads((laptop / ".sdd" / "state" / "C-0.json").read_text()) == {"id": "C-0", "closed": True}


def test_fr17_rewrites_the_worktree_path_each_way_and_uploads_no_local_path(tmp_path):
    laptop = tmp_path / "laptop"
    make_driver_folders(laptop)
    job = tmp_path / "job"

    pack_state(FeatureState(laptop, FEATURE_ID, KEEP), tmp_path / "in.tar.gz", "to_job")
    unpack_state(tmp_path / "in.tar.gz", FeatureState(job, FEATURE_ID, KEEP), "to_job")

    job_state = json.loads((job / ".sdd" / "state" / "F-900.json").read_text())
    assert job_state["worktree"] == str(job / ".sdd" / "worktrees" / FEATURE_ID)
    assert str(laptop).encode() not in (tmp_path / "in.tar.gz").read_bytes()
    with tarfile.open(tmp_path / "in.tar.gz") as tar:
        packed_state = json.load(tar.extractfile("state/F-900.json"))
    assert packed_state["worktree"] == ".sdd/worktrees/F-900"


def test_fr16_another_started_feature_reads_as_having_no_run_state_in_the_job(tmp_path):
    """T036 finding (9 Dec 2026): `sdd status` reads the worktree of every started feature, so in
    the job another feature's state with no worktree stopped it (KeyError: 'worktree'). The job
    has no worktree for another feature: its state names the folder it would have, which is absent."""
    laptop = tmp_path / "laptop"
    make_driver_folders(laptop)
    (laptop / ".sdd" / "state" / "F-901.json").write_text(json.dumps(
        {"id": "F-901", "worktree": str(laptop / ".sdd" / "worktrees" / "F-901"), "run_id": "run9"}))
    job = tmp_path / "job"

    pack_state(FeatureState(laptop, FEATURE_ID, KEEP), tmp_path / "in.tar.gz", "to_job")
    unpack_state(tmp_path / "in.tar.gz", FeatureState(job, FEATURE_ID, KEEP), "to_job")

    other = json.loads((job / ".sdd" / "state" / "F-901.json").read_text())
    assert other["worktree"] == str(job / ".sdd" / "worktrees" / "F-901")
    assert not (job / ".sdd" / "worktrees" / "F-901").exists()
    assert other["run_id"] == "run9"
    assert str(laptop).encode() not in (tmp_path / "in.tar.gz").read_bytes()   # still no laptop folder


def test_fr16_git_ignored_worktree_files_come_back_byte_for_byte(tmp_path):
    job = tmp_path / "job"
    job_worktree = make_driver_folders(job)
    (job_worktree / ".sdd-verify" / "verify.log").write_bytes(b"\x00binary\xfflog\n")
    laptop = tmp_path / "laptop"
    laptop_worktree = make_driver_folders(laptop)

    pack_state(FeatureState(job, FEATURE_ID, KEEP), tmp_path / "out.tar.gz", "to_laptop")
    unpack_state(tmp_path / "out.tar.gz", FeatureState(laptop, FEATURE_ID, KEEP), "to_laptop")

    assert (laptop_worktree / ".sdd-verify" / "verify.log").read_bytes() == b"\x00binary\xfflog\n"
    assert (laptop_worktree / ".specify" / "workflows" / "runs" / "run1" / "state.json").read_bytes() == \
        b'{"status": "failed"}\n'


def test_fr16_a_file_removed_in_the_job_is_removed_on_the_laptop(tmp_path):
    job = tmp_path / "job"
    make_driver_folders(job)
    (job / ".sdd" / "review" / FEATURE_ID / ".pending-plan").unlink()
    laptop = tmp_path / "laptop"
    make_driver_folders(laptop)

    pack_state(FeatureState(job, FEATURE_ID, KEEP), tmp_path / "out.tar.gz", "to_laptop")
    unpack_state(tmp_path / "out.tar.gz", FeatureState(laptop, FEATURE_ID, KEEP), "to_laptop")

    assert not (laptop / ".sdd" / "review" / FEATURE_ID / ".pending-plan").exists()


def write_archive_with_member(path, name):
    with tarfile.open(path, "w:gz") as tar:
        data = b"x"
        info = tarfile.TarInfo(name)
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))


@pytest.mark.parametrize("bad_name", ["../outside.txt", "state/../../outside.txt", "/etc/outside.txt",
                                      "elsewhere/F-900.json", "approvals/F-901/spec.json"])
def test_fr17_refuses_an_archive_with_a_path_outside_the_expected_folders(tmp_path, bad_name):
    write_archive_with_member(tmp_path / "bad.tar.gz", bad_name)

    with pytest.raises(ArchiveError, match="unexpected path"):
        unpack_state(tmp_path / "bad.tar.gz", FeatureState(tmp_path / "job", FEATURE_ID, KEEP), "to_job")
