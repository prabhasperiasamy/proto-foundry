"""tools/sdd_amend_constitution.py: the G1 record follows a hand-made constitution change in the same commit
(docs/lessons.md, lesson 1). Held against a product written by `sdd-engine init` from this checkout."""
import hashlib
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import sdd_init  # noqa: E402
import sdd_governed  # noqa: E402

spec = importlib.util.spec_from_file_location("sdd_engine", REPO / "tools" / "sdd_engine.py")
sdd_engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sdd_engine)
spec = importlib.util.spec_from_file_location("sdd_amend_constitution", REPO / "tools" / "sdd_amend_constitution.py")
amend_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(amend_tool)

G1 = REPO.joinpath(amend_tool.G1).relative_to(REPO).as_posix()


@pytest.fixture
def product(tmp_path) -> Path:
    """A new product with an approved constitution: the init output, the draft made the constitution, G1 written."""
    folder = tmp_path / "product"
    options = sdd_init.ProductOptions(name="Fieldnotes", owner_github="jane-owner", owner_name="Jane Owner",
                                      delegate_github="fieldnotes-coordinator", delegate_name="Fieldnotes coordinator",
                                      expires="2099-12-31")
    sdd_init.init(REPO, folder, options, sdd_engine.install, sdd_engine.read_manifest, today="2026-12-24")
    constitution = folder / sdd_governed.CONSTITUTION
    constitution.parent.mkdir(parents=True, exist_ok=True)
    constitution.write_text((folder / sdd_governed.DRAFT).read_text())
    sdd_governed.write_record(folder, "G1", None, "jane-owner", "Jane Owner", None, "first approval")
    # The gate check chains G0 before G1; a G0 record bound to the seeded baseline manifest draft stands in.
    manifest = folder / "governance/packs/baseline/BASELINE-MANIFEST.draft.md"
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
    (folder / "governance/approvals/project/G0.yaml").write_text(
        'gate: G0\nfeature: project\ndecision: approved\napprover: "Jane Owner"\napprover_github: "jane-owner"\n'
        'role: product owner\ndate: "2026-12-24"\nconditions: []\nartifacts:\n'
        f'  - path: governance/packs/baseline/BASELINE-MANIFEST.draft.md\n    sha256: "{digest}"\nnotes: "test"\n')
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=folder, check=True)
    return folder


def gate_check(product: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "governance/scripts/check_gate.py", "--gate", "G1"],
                          cwd=product, capture_output=True, text=True)


def test_nothing_to_record_while_g1_binds_the_constitution_as_it_is(product):
    with pytest.raises(amend_tool.Nothing):
        amend_tool.amend(product, "jane-owner", "Jane Owner", "no change")
    assert "first approval" in (product / G1).read_text()


def test_a_hand_made_change_gets_its_record_and_one_commit_for_both(product):
    constitution = product / sdd_governed.CONSTITUTION
    constitution.write_text(constitution.read_text() + "\nArticle 9.4: an added sentence.\n")
    assert gate_check(product).returncode != 0, "the check must see the stale G1 first"

    text = amend_tool.amend(product, "jane-owner", "Jane Owner", "Article 9.4 added")

    record = (product / G1).read_text()
    assert f'sha256: "{sdd_governed.sha256(constitution)}"' in record
    assert 'approver_github: "jane-owner"' in record and "Article 9.4 added" in record
    assert gate_check(product).returncode == 0, gate_check(product).stdout + gate_check(product).stderr
    assert f"git -C {product.resolve()} add {sdd_governed.CONSTITUTION} {G1} && " in text
    assert 'commit -m "constitution: Article 9.4 added"' in text


def test_an_agent_login_is_refused_without_a_delegation_for_it(product):
    (product / sdd_governed.CONSTITUTION).write_text("changed\n")
    with pytest.raises(sdd_governed.Problem):
        amend_tool.amend(product, "some-agent", "Some Agent", "x")


def test_the_command_line_reports_the_outcome(product, capsys):
    (product / sdd_governed.CONSTITUTION).write_text("changed\n")
    assert amend_tool.main(["--repo", str(product), "--by", "jane-owner", "--name", "Jane Owner", "--notes", "x"]) == 0
    assert "G1 re-approved by Jane Owner (jane-owner)" in capsys.readouterr().out
    assert amend_tool.main(["--repo", str(product), "--by", "jane-owner", "--name", "Jane Owner", "--notes", "x"]) == 0
    assert "nothing to record" in capsys.readouterr().out
