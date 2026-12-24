"""sdd-engine init (tools/sdd_init.py): a new product from this engine checkout, in one command.

These tests run init against this repository itself as the engine, so they prove what a person gets:
a product that the lock check accepts, that the driver reads, whose hooks pass their own tests, and
whose delegation record the gate policy can approve under. Nothing of the first product may appear.
"""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import sdd_init  # noqa: E402

spec = importlib.util.spec_from_file_location("sdd_engine", REPO / "tools" / "sdd_engine.py")
sdd_engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sdd_engine)

OPTIONS = dict(name="Fieldnotes", owner_github="jane-owner", owner_name="Jane Owner",
               delegate_github="fieldnotes-coordinator", delegate_name="Fieldnotes coordinator", expires="2099-12-31")


def options(**changes) -> sdd_init.ProductOptions:
    return sdd_init.ProductOptions(**{**OPTIONS, **changes})


@pytest.fixture(scope="module")
def product(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("init") / "fieldnotes"
    report = sdd_init.init(REPO, folder, options(), sdd_engine.install, sdd_engine.read_manifest, today="2026-12-24")
    assert report.kept == [], report.kept
    return folder


# --- what init writes -------------------------------------------------------------------------------------------

def test_the_products_own_copy_of_the_installer_runs_without_init(product):
    """A product gets tools/sdd_engine.py but not sdd_init.py: its copy must still check, diff and upgrade."""
    assert not (product / "tools" / "sdd_init.py").exists()
    result = subprocess.run([sys.executable, "tools/sdd_engine.py", "check", "--from", str(REPO), "--in", "."],
                            cwd=product, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "ok" in result.stdout
    helptext = subprocess.run([sys.executable, "tools/sdd_engine.py", "--help"], cwd=product,
                              capture_output=True, text=True).stdout
    assert "init" not in helptext.split("{")[1].split("}")[0]


def test_the_lock_check_accepts_the_new_product(product):
    report = sdd_engine.check(product)
    assert report.ok and report.changed == [] and report.missing == []


def test_the_cloud_settings_carry_the_products_values_and_keep_the_sample_shape(product):
    text = (product / "sdd-cloud.yaml").read_text()
    assert "sdd-cloud settings for Fieldnotes, written by sdd-engine init on 2026-12-24" in text
    assert "base_branch: main\n" in text and "region: australia-southeast1\n" in text
    assert "bucket_prefix: fieldnotes" in text
    assert "browser_channel_env: FIELDNOTES_BROWSER_CHANNEL" in text and "SAMPLE_BROWSER_CHANNEL" not in text
    settings = yaml.safe_load(text)
    assert settings["stage_classes"] == yaml.safe_load((REPO / "sdd-cloud.yaml").read_text())["stage_classes"]


def test_the_backlog_is_born_two_gate(product):
    defaults = yaml.safe_load((product / "features.yml").read_text())["defaults"]
    assert defaults["governed_gates"] == "policy"
    assert all(tier == ["start", "pr"] for tier in defaults["gate_policy"].values())


def test_the_code_owners_file_names_the_owner_only(product):
    text = (product / ".github" / "CODEOWNERS").read_text()
    logins = {word for word in text.split() if word.startswith("@")}
    assert logins == {"@jane-owner"}


def test_the_agents_file_names_the_product_and_nothing_of_the_first_product(product):
    text = (product / "AGENTS.md").read_text()
    assert "- Product: Fieldnotes:" in text
    for word in ("SRIH", "Stakeholder", "UST", "Dataverse", "Copy to repo root"):
        assert word not in text, word


def test_the_agents_file_hands_the_gate_watch_to_the_coordinator_pass(product):
    # ENG-01, ENG1-FR-11: the pass holds the watch; a session reads status and keeps no list of its own.
    text = (product / "AGENTS.md").read_text()
    assert "The gate watch (the coordinator pass)" in text and "sdd-pass" in text and "gate-overdue" in text
    assert "sdd-cloud status" in text and "keeps no list" in text
    assert "re-arm" not in text and "recurring check" not in text   # the laptop alarm is gone from the rule


def test_the_constitution_draft_has_the_delegated_approvals_article(product):
    text = (product / sdd_init.CONSTITUTION_DRAFT).read_text()
    assert sdd_init.ARTICLE_2_1_DELEGATED in text and sdd_init.ARTICLE_2_1_ORIGINAL not in text


def test_the_delegation_record_is_the_one_the_gate_policy_approves_under(product):
    record = yaml.safe_load((product / sdd_init.DELEGATION).read_text())
    assert record["id"] == "DLG-001" and record["delegate_github"] == "fieldnotes-coordinator"
    assert record["delegated_by_github"] == "jane-owner" and record["expires"] == "2099-12-31"
    assert record["wave_approvals"] is False and record["features_named"] == []
    governed = importlib.util.spec_from_file_location("sdd_governed", product / "tools" / "sdd_governed.py")
    module = importlib.util.module_from_spec(governed)
    governed.loader.exec_module(module)
    assert module.policy_approver(product) == ("fieldnotes-coordinator", "Fieldnotes coordinator")


def test_the_library_documents_folders_and_seeds_are_in_place(product):
    manifest = sdd_engine.read_manifest(REPO)
    for entry in manifest["library_files"]["library_installed"]:
        assert (product / entry["path"]).is_file(), entry["path"]
    for folder in sdd_init.FOLDERS:
        assert (product / folder / ".gitkeep").exists(), folder
    for _, target in sdd_init.SEEDS:
        assert (product / target).is_file(), target
    assert "Add the prefixes this product's baseline uses" in (product / "governance/trace-prefixes.txt").read_text()


def test_nothing_in_the_new_product_names_the_first_product(product):
    hits = []
    for path in product.rglob("*"):
        if path.is_file() and path.suffix in (".yaml", ".yml", ".md", ".py", ".json", ".txt", ".env", "") \
                and ".git/" not in str(path) and "tools/sdd-cloud/docs" not in str(path) and "library" not in path.parts:
            try:
                text = path.read_text()
            except UnicodeDecodeError:
                continue
            if "SRIH" in text or "srih" in text:
                hits.append(str(path.relative_to(product)))
    # The skills, agents, instructions and standards the library ships are the first product's domain packs
    # for now (docs/independence.md, "domain packs"). Three library files wait for the owner to sync them from
    # tools/sdd_init_templates/library-neutral/ (docs/owner-steps.md); everything else must be clean.
    domain_packs = (".claude/skills/", ".github/skills/", ".github/agents/", ".github/instructions/",
                    ".github/prompts/", ".github/copilot-instructions.md", ".github/hooks/",
                    ".claude/hooks/protected_paths.py", "governance/prompts/", "governance/harness/",
                    "governance/standards/", "governance/semantics/", "governance/regulatory/",
                    "governance/agentic/", "governance/evals/", "governance/templates/", "governance/gates/",
                    ".specify/presets/")
    pending_owner_sync = set()
    unexplained = [h for h in hits if not h.startswith(domain_packs) and h not in pending_owner_sync]
    assert unexplained == [], unexplained


# --- the product works ------------------------------------------------------------------------------------------

def test_the_driver_reads_the_new_product(product):
    run = subprocess.run([sys.executable, "tools/sdd.py", "status"], cwd=product, capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "HOME": str(product)})
    assert run.returncode == 0, run.stderr
    assert "needs constitution" in run.stdout


def test_the_hooks_pass_their_own_tests_in_the_new_product(product):
    run = subprocess.run([sys.executable, "governance/scripts/test_hooks.py"], cwd=product, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "OK" in run.stderr + run.stdout


# --- refusals -----------------------------------------------------------------------------------------------------

def test_init_refuses_a_product_that_has_the_engine(tmp_path):
    folder = tmp_path / "again"
    sdd_init.init(REPO, folder, options(), sdd_engine.install, sdd_engine.read_manifest, today="2026-12-24")
    with pytest.raises(sdd_init.InitRefusal, match="already has the engine installed"):
        sdd_init.init(REPO, folder, options(), sdd_engine.install, sdd_engine.read_manifest)


def test_init_keeps_a_file_the_product_already_has(tmp_path):
    folder = tmp_path / "kept"
    folder.mkdir()
    (folder / "AGENTS.md").write_text("# mine\n")
    report = sdd_init.init(REPO, folder, options(), sdd_engine.install, sdd_engine.read_manifest, today="2026-12-24")
    assert (folder / "AGENTS.md").read_text() == "# mine\n" and report.kept == ["AGENTS.md"]


@pytest.mark.parametrize("changes, message", [
    (dict(expires="2020-01-01"), "has not passed"),
    (dict(expires="next year"), "YYYY-MM-DD"),
    (dict(delegate_github="jane-owner"), "must not be the owner"),
    (dict(slug="Field Notes"), "not a plain name"),
    (dict(owner_github="jane owner"), "not a GitHub login"),
])
def test_options_refuse_what_a_person_must_settle_first(changes, message):
    with pytest.raises(sdd_init.InitRefusal, match=message):
        options(**changes)


def test_the_slug_comes_from_the_name():
    assert options(name="Field Notes 2").slug == "field-notes-2"
    assert options(name="Field Notes 2").bucket_prefix == "field-notes-2"
