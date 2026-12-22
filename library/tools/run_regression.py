#!/usr/bin/env python3
"""Regression and end-to-end test for the governed SDD library.

  python3 tools/run_regression.py                 # everything that can run here
  python3 tools/run_regression.py --specs ../specs --tools ../.tools

It answers three questions and prints one line per check:

  1. Is the library itself sound?      (files parse, inventory matches, links resolve)
  2. Does it install and work?         (install into an empty repo, run every check there,
                                        walk the gates end to end, install into Spec Kit)
  3. Does it match the specifications? (the latest spec versions agree with each other
                                        and with the integration catalogue)

A check that needs a tool which is not installed is reported as SKIPPED, never as passed.
Run from the library root. It writes only to a temporary folder, which it deletes.
Needs PyYAML and jsonschema for some checks; it finds a Python that has them.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = []          # (group, name, outcome, detail)
PASS, FAIL, SKIP = "PASS", "FAIL", "SKIPPED"


# ----------------------------------------------------------------------------- helpers

def record(group, name, ok, detail=""):
    """Store one result. `ok` is True, False, or None for skipped."""
    outcome = SKIP if ok is None else (PASS if ok else FAIL)
    RESULTS.append((group, name, outcome, detail))
    print(f"  {outcome:8} {name}" + (f"  [{detail}]" if detail else ""))


def run(command, cwd=None, env=None, stdin=None):
    """Run a command and return (exit code, combined output)."""
    result = subprocess.run(command, cwd=cwd, env=env, input=stdin, capture_output=True, text=True)
    return result.returncode, result.stdout + result.stderr


def python_with(*modules):
    """Return a Python interpreter that can import the given modules, or None."""
    for candidate in [sys.executable, "/usr/bin/python3", shutil.which("python3")]:
        if candidate and run([candidate, "-c", "import " + ", ".join(modules)])[0] == 0:
            return candidate
    return None


def last_line(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1][:110] if lines else ""


def library_files(*suffixes):
    for folder, subfolders, names in os.walk(LIB):
        subfolders[:] = [name for name in subfolders if name not in (".git", "__pycache__")]
        for name in names:
            if name.endswith(suffixes):
                yield os.path.join(folder, name)


def latest(specs, stem):
    """Return the newest version of a specification, by the version in its file name."""
    files = glob.glob(os.path.join(specs, f"SRIH_{stem}_Specification_v*.md"))
    def version(path):
        return tuple(int(part) for part in re.search(r"_v(\d+)_(\d+)\.md$", path).groups())
    return max(files, key=version) if files else None


# ----------------------------------------------------------------------------- 1. the library itself

def check_library(py):
    group = "1 Library"
    print("\n1. Is the library itself sound?")

    code, out = run([sys.executable, "tools/build_inventory.py", "--check"], cwd=LIB)
    record(group, "Inventory matches the frozen manifest", code == 0, last_line(out))

    bad = [path for path in library_files(".json") if not _parses_json(path)]
    record(group, "Every JSON file parses", not bad, ", ".join(os.path.relpath(p, LIB) for p in bad))

    if py:
        script = ("import sys, yaml\nbad = []\nfor p in sys.argv[1:]:\n    try: list(yaml.safe_load_all(open(p)))\n"
                  "    except Exception as e: bad.append(p)\nprint(' '.join(bad)); sys.exit(1 if bad else 0)")
        code, out = run([py, "-c", script] + list(library_files(".yaml", ".yml")))
        record(group, "Every YAML file parses", code == 0, out.strip()[:110])
    else:
        record(group, "Every YAML file parses", None, "no Python with PyYAML")

    bad = []
    for path in library_files(".py"):
        try:
            compile(open(path).read(), path, "exec")
        except SyntaxError:
            bad.append(os.path.relpath(path, LIB))
    record(group, "Every Python file compiles", not bad, ", ".join(bad))

    code, out = run([sys.executable, "tools/review_library.py", ".", "--out", os.devnull], cwd=LIB)
    match = re.search(r"(\d+)/(\d+) types found, (\d+)/(\d+) enforcement", out)
    complete = bool(match) and match.group(1) == match.group(2) and match.group(3) == match.group(4)
    record(group, "All template types and enforcement items present", complete, last_line(out).split(": ", 1)[-1])

    if py:
        script = ("import os, yaml\nreg = yaml.safe_load(open('00-governance/PROMPT-REGISTRY.yaml'))\n"
                  "cases = yaml.safe_load(open('I-prompt-evaluation/eval-cases.yaml'))['cases']\n"
                  "ids = {a['id'] for a in reg['assets']}; cid = {c['id'] for c in cases}\n"
                  "bad = [a['path'] for a in reg['assets'] if not os.path.exists(a['path'])]\n"
                  "bad += [e for a in reg['assets'] for e in a['evals'] if e not in cid]\n"
                  "bad += [c['id'] for c in cases if c['prompt'] not in ids]\n"
                  "print(' '.join(bad)); raise SystemExit(1 if bad else 0)")
        code, out = run([py, "-c", script], cwd=LIB)
        record(group, "Registry paths and eval links resolve", code == 0, out.strip()[:110])

    code, out = run([sys.executable, "H-enforcement-configs/governance-scripts/test_hooks.py"], cwd=LIB)
    record(group, "Guardrail hook unit tests", code == 0, last_line(out.replace("\nOK", " OK")))

    stale = _stale_phrases()
    record(group, "No wording left from superseded decisions", not stale, "; ".join(stale)[:160])


def _parses_json(path):
    try:
        json.load(open(path))
        return True
    except ValueError:
        return False


def _stale_phrases():
    """Phrases that were true of an earlier version and must not survive as live guidance.
    The changelog, the freeze record and the review record are history, so they are not searched."""
    history = ("CHANGELOG.md", "FROZEN-INVENTORY.md", "pack-alignment-review.md", "INVENTORY.md", "run_regression.py")
    phrases = ["_template/SKILL.md", "Specification v1.3 (draft)", "Simulation Specification v1.4", "Data Specification v1.2",
               "Not yet run.", "written, not yet run"]
    found = []
    for path in library_files(".md", ".yaml", ".yml", ".py", ".json", ".toml", ".cjs", ".rego"):
        if path.endswith(history):
            continue
        text = " ".join(open(path, errors="ignore").read().lower().split())   # one line, so a wrapped phrase is still found
        found += [f"{os.path.relpath(path, LIB)}: '{phrase}'" for phrase in phrases if phrase.lower() in text]
    return found


# ----------------------------------------------------------------------------- 2. install and use

def check_install(py, work):
    group = "2 Install"
    print("\n2. Does it install and work in an empty repository?")
    repo = os.path.join(work, "product")
    os.makedirs(repo)
    run(["git", "init", "-q", "-b", "main"], cwd=repo)

    code, out = run([sys.executable, os.path.join(LIB, "tools/install_into_repo.py"), "--target", repo])
    record(group, "Install into an empty repository", code == 0, next((l for l in out.splitlines() if l.startswith("Copied")), ""))

    if not py:
        record(group, "Checks in the installed layout", None, "no Python with PyYAML and jsonschema")
        return repo
    for script in ["check_skills", "check_registers", "check_residency", "check_graph_scopes"]:
        code, out = run([py, f"governance/scripts/{script}.py"], cwd=repo)
        record(group, f"{script}.py in the installed layout", code == 0, last_line(out))
    code, out = run([sys.executable, "governance/scripts/test_hooks.py"], cwd=repo)
    record(group, "test_hooks.py in the installed layout", code == 0, last_line(out.replace("\nOK", " OK")))

    missing = _unresolved_paths(repo)
    record(group, "Every governance path cited in an installed file exists", not missing, ", ".join(missing)[:160])
    return repo


def _unresolved_paths(repo):
    """Find files that the installed guidance points to but that are not there."""
    cited = set()
    pattern = re.compile(r"(?:governance|\.github|\.claude)/[A-Za-z0-9_./-]+\.(?:md|yaml|yml|py|json)")
    for folder, _, names in os.walk(repo):
        if ".git" in folder.split(os.sep):
            continue
        for name in names:
            if name.endswith((".md", ".yaml", ".yml", ".py", ".json")):
                cited.update(pattern.findall(open(os.path.join(folder, name), errors="ignore").read()))
    # Files that people or later stages create are not expected to exist in a fresh install.
    created_later = ("governance/baseline/", "governance/approvals/", "governance/packs/", "governance/handoffs/",
                     "governance/stops/", "governance/defects/", "governance/evals/results", "governance/prompts/reviews/E",
                     "/NAME/", "<", "G#", "governance/scripts/check_gate.py.", ".github/workflows/sdd-gates.yml.",
                     ".claude/settings.local.json",
                     "governance/decisions/single-approver-waiver.yaml")   # written by a person, only on a one-person project   # a developer's own file; named only in a hook test
    missing = sorted(path for path in cited
                     if not os.path.exists(os.path.join(repo, path)) and not any(mark in path for mark in created_later))
    return missing


def check_gates_end_to_end(py, repo, specs):
    """Walk one feature through the gates the way a team would, checking that each gate
    blocks when it should and opens when a person has approved the exact files."""
    group = "3 Gates"
    print("\n3. Do the gates hold, end to end?")
    if not py:
        record(group, "Gate walk-through", None, "no Python with PyYAML")
        return
    gate = [py, "governance/scripts/check_gate.py"]
    trace = [py, "governance/scripts/check_traceability.py"]

    def sha(path):
        return run(gate + ["--hash", path], cwd=repo)[1].split()[0]

    def approve(gate_id, scope, paths, approver="jane-architect"):
        folder = os.path.join(repo, "governance/approvals", scope)
        os.makedirs(folder, exist_ok=True)
        artifacts = "".join(f"  - path: {p}\n    sha256: \"{sha(p)}\"\n" for p in paths)
        open(os.path.join(folder, f"{gate_id}.yaml"), "w").write(
            f"gate: {gate_id}\nfeature: {scope}\ndecision: approved\napprover: \"Jane Architect\"\n"
            f"approver_github: \"{approver}\"\nrole: architect\ndate: \"2026-12-01\"\nartifacts:\n{artifacts}")

    # --- G0: the baseline is the approved specifications, bound by hash
    baseline = os.path.join(repo, "governance/baseline")
    os.makedirs(baseline, exist_ok=True)
    names = {"functional-spec.md": "Functional", "nfr-spec.md": "Non_Functional"}
    rows = []
    for target, stem in names.items():
        source = latest(specs, stem) if specs else None
        text = open(source).read() if source else f"# {stem}\nFS-CAP-01 placeholder\nNFR-INT-05 placeholder\n"
        open(os.path.join(baseline, target), "w").write(text)
        rows.append(f"| {stem} | governance/baseline/{target} | draft | Owner | 2026-12-01 | {sha('governance/baseline/' + target)} |")
    manifest = "governance/baseline/BASELINE-MANIFEST.md"
    open(os.path.join(repo, manifest), "w").write("| Input | Path | Version | Owner | Approved date | SHA-256 |\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
    record(group, "Baseline hashes verify", run(gate + ["--baseline"], cwd=repo)[0] == 0)

    with open(os.path.join(baseline, "nfr-spec.md"), "a") as handle:
        handle.write("\nA silent edit after approval.\n")
    record(group, "A baseline edited after approval is reported stale", run(gate + ["--baseline"], cwd=repo)[0] == 1)
    text = open(os.path.join(baseline, "nfr-spec.md")).read().replace("\nA silent edit after approval.\n", "")
    open(os.path.join(baseline, "nfr-spec.md"), "w").write(text)

    record(group, "G0 fails with no approval record", run(gate + ["--gate", "G0"], cwd=repo)[0] == 1)
    approve("G0", "project", [manifest], approver="copilot-agent")
    record(group, "G0 fails when the approver is an agent account", run(gate + ["--gate", "G0"], cwd=repo)[0] == 1)
    approve("G0", "project", [manifest])
    record(group, "G0 passes with a human approval bound to the manifest", run(gate + ["--gate", "G0"], cwd=repo)[0] == 0)

    constitution = ".specify/memory/constitution.md"
    os.makedirs(os.path.join(repo, ".specify/memory"), exist_ok=True)
    shutil.copyfile(os.path.join(repo, "governance/packs/constitution/constitution.draft.md"), os.path.join(repo, constitution))
    approve("G1", "project", [constitution])

    # --- one feature, from spec to tasks
    feature = "001-save-email"
    folder = os.path.join(repo, "specs", feature)
    os.makedirs(folder)
    open(os.path.join(folder, "spec.md"), "w").write(
        "# Save an email\n- FS-CAP-01 One-click save (src: FS-CAP-01 @ functional-spec v1.4)\n"
        "- NFR-INT-05 Connector modes (src: NFR-INT-05 @ nfr-spec v1.4)\n- SIM-CON-08 Connector tests (src: SIM-CON-08 @ simulation-spec v1.4)\n")
    record(group, "G2 fails before the spec is approved", run(gate + ["--feature", "001", "--gate", "G2"], cwd=repo)[0] == 1)
    approve("G2", feature, [f"specs/{feature}/spec.md"])
    record(group, "G2 passes once a person approves the spec", run(gate + ["--feature", "001", "--gate", "G2"], cwd=repo)[0] == 0)

    # --- the driver calls a feature F-001; Spec Kit calls it 001. Both must find the same record.
    record(group, "Traceability check accepts the driver's feature id (F-001)",
           "No specs folder" not in run(trace + ["--feature", "F-001", "--stage", "tasks"], cwd=repo)[1])
    record(group, "Gate check accepts the driver's feature id (F-001)", run(gate + ["--feature", "F-001", "--gate", "G2"], cwd=repo)[0] == 0)

    # --- the agent runs this check with whatever python3 it finds, which may have no PyYAML
    bare = [sys.executable, "-S", "-c",
            "import sys; sys.modules['yaml'] = None; sys.argv = ['check_gate.py'] + sys.argv[1:]; "
            "exec(open('governance/scripts/check_gate.py').read())"]
    record(group, "Gate check passes without PyYAML", run(bare + ["--feature", "001", "--gate", "G2"], cwd=repo)[0] == 0)
    record(group, "Gate check still fails a missing record without PyYAML", run(bare + ["--feature", "001", "--gate", "G3"], cwd=repo)[0] == 1)

    # --- one person in every role: only a current waiver lets the author approve their own work
    own_work = gate + ["--feature", "001", "--gate", "G2", "--pr-author", "jane-architect"]
    waiver = os.path.join(repo, "governance/decisions/single-approver-waiver.yaml")
    record(group, "The author of a pull request cannot approve it", run(own_work, cwd=repo)[0] == 1)
    open(waiver, "w").write('id: WVR-001\napprover_github: "jane-architect"\nexpires: "2999-12-31"\n')
    record(group, "A current single-approver waiver allows it", run(own_work, cwd=repo)[0] == 0)
    open(waiver, "w").write('id: WVR-001\napprover_github: "jane-architect"\nexpires: "2020-01-01"\n')
    record(group, "An expired waiver does not", run(own_work, cwd=repo)[0] == 1)
    open(waiver, "w").write('id: WVR-001\napprover_github: "someone-else"\nexpires: "2999-12-31"\n')
    record(group, "A waiver for another person does not", run(own_work, cwd=repo)[0] == 1)
    os.remove(waiver)

    with open(os.path.join(folder, "spec.md"), "a") as handle:
        handle.write("- FS-CAP-02 Scope added after approval\n")
    record(group, "A spec changed after approval makes G2 stale", run(gate + ["--feature", "001", "--gate", "G2"], cwd=repo)[0] == 1)
    approve("G2", feature, [f"specs/{feature}/spec.md"])

    open(os.path.join(folder, "plan.md"), "w").write("# Plan\nMaps FS-CAP-01, FS-CAP-02, NFR-INT-05, SIM-CON-08.\n")
    approve("G3", feature, [f"specs/{feature}/plan.md"])
    tasks = ("- [ ] T001 [FS-CAP-01] Contract test for the mail connector — connectors/outlook-mail/mail.contract.test.ts\n"
             "- [ ] T002 [FS-CAP-01, NFR-INT-05] Mail connector in simulated mode — connectors/outlook-mail/connector.ts\n"
             "- [ ] T003 [FS-CAP-02] Calendar match — services/bff/src/domain/calendarMatch.ts\n")
    open(os.path.join(folder, "tasks.md"), "w").write(tasks)
    code, out = run(trace + ["--feature", "001", "--stage", "tasks"], cwd=repo)
    record(group, "Traceability fails when a requirement has no task (SIM-CON-08)", code == 1 and "SIM-CON-08" in out)
    open(os.path.join(folder, "tasks.md"), "w").write(tasks + "- [ ] T004 [SIM-CON-08] Fault-mode tests for the mail connector — connectors/outlook-mail/faults.test.ts\n")
    code, out = run(trace + ["--feature", "001", "--stage", "tasks"], cwd=repo)
    record(group, "Traceability passes when every requirement has a task", code == 0, last_line(out))

    approve("G4", feature, [f"specs/{feature}/tasks.md"])
    record(group, "G4 passes with the whole chain approved", run(gate + ["--feature", "001", "--gate", "G4"], cwd=repo)[0] == 0)
    ticked = open(os.path.join(folder, "tasks.md")).read().replace("- [ ] T001", "- [x] T001")
    open(os.path.join(folder, "tasks.md"), "w").write(ticked)
    record(group, "Ticking a finished task keeps G4 valid", run(gate + ["--feature", "001", "--gate", "G4"], cwd=repo)[0] == 0)
    open(os.path.join(folder, "tasks.md"), "w").write(ticked + "- [ ] T005 [FS-CAP-01] An unapproved extra task\n")
    record(group, "Adding a task after approval makes G4 stale", run(gate + ["--feature", "001", "--gate", "G4"], cwd=repo)[0] == 1)


def check_spec_kit(work):
    group = "4 Spec Kit"
    print("\n4. Does it install into Spec Kit?")
    if not shutil.which("specify"):
        record(group, "Preset and extension install", None, "specify CLI not installed")
        return
    repo = os.path.join(work, "speckit")
    os.makedirs(repo)
    run(["git", "init", "-q"], cwd=repo)
    run(["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-q", "--allow-empty", "-m", "init"], cwd=repo)
    version = run(["specify", "--version"])[1].strip()
    code, out = run(["specify", "init", "--here", "--integration", "claude", "--force"], cwd=repo, stdin="")
    record(group, f"specify init ({version})", code == 0)
    code, out = run(["specify", "preset", "add", "--dev", os.path.join(LIB, "C-speckit-preset-governed-sdd"), "--priority", "5"], cwd=repo, stdin="")
    record(group, "Preset installs", code == 0 and "installed" in out)
    code, out = run(["specify", "extension", "add", "--dev", os.path.join(LIB, "H-enforcement-configs/speckit-extension-govgates")], cwd=repo, stdin="")
    record(group, "Gate extension installs", code == 0)

    expected = {"plan": ["technology-radar.yaml", "Simplicity check", "integration-catalogue.yaml"], "specify": ["Governance flags"],
                "tasks": ["required task types"], "implement": ["readable-code", "check_residency.py"]}
    for command, phrases in expected.items():
        files = [f for f in glob.glob(os.path.join(repo, ".claude", "**", "*.md"), recursive=True)
                 if f"speckit-{command}" in f or f"speckit.{command}." in f]
        text = "".join(open(f).read() for f in files)
        has_core = len(text.splitlines()) > 60      # the core Spec Kit steps are still there
        missing = [p for p in phrases if p not in text]
        record(group, f"/speckit.{command} holds the governance text and the core steps", bool(files) and has_core and not missing, ", ".join(missing))


# ----------------------------------------------------------------------------- 3. the specifications

def check_specs(py, specs):
    group = "5 Specs"
    print("\n5. Do the specifications agree with each other and with the library?")
    if not specs or not os.path.isdir(specs):
        record(group, "Specification checks", None, "no --specs folder")
        return
    docs = {key: latest(specs, stem) for key, stem in
            {"FS": "Functional", "NFR": "Non_Functional", "SIM": "Integration_Simulation", "SYN": "Synthetic_Data"}.items()}
    record(group, "Latest version of all four specifications found", all(docs.values()),
           ", ".join(os.path.basename(p).replace("SRIH_", "").replace("_Specification", "").replace(".md", "") for p in docs.values() if p))
    if not all(docs.values()):
        return
    text = {key: open(path).read() for key, path in docs.items()}

    # Each document names the current version of its companions.
    wrong = []
    for key, body in text.items():
        header = "\n".join(body.splitlines()[:14])
        for other, path in docs.items():
            current = re.search(r"_v(\d+)_(\d+)\.md$", path)
            name = {"FS": "Functional Specification", "NFR": "Non-Functional Specification",
                    "SIM": "Integration Simulation Specification", "SYN": "Synthetic Data Specification"}[other]
            for cited in re.findall(re.escape(name) + r" v(\d+)\.(\d+)", header):
                if other != key and cited != current.groups():
                    wrong.append(f"{key} cites {other} v{'.'.join(cited)}")
    record(group, "Each specification names the current version of its companions", not wrong, "; ".join(wrong))

    # Every ID cited in one document is defined in the document that owns it.
    row = r"^\| ({}) \|"
    defined = {
        "FS": set(re.findall(row.format(r"FS-[A-Z0-9]+-\d+"), text["FS"], re.M)),
        "NFR": set(re.findall(row.format(r"NFR-[A-Z]+-[A-Z]?\d+"), text["NFR"], re.M)),
        "SIM": set(re.findall(row.format(r"SIM-[A-Z0-9]+-\d+|IT-\d+|CON-\d+"), text["SIM"], re.M)),
        "SYN": set(re.findall(row.format(r"SYN-[A-Z]+-\d+"), text["SYN"], re.M)),
    }
    # The client's Statement of Requirements also uses "NFR-SEC-nn"; this specification's own security IDs
    # always carry a letter (NFR-SEC-A01), so plain "NFR-SEC-22" is not ours and is not checked.
    cite = {"FS": r"FS-[A-Z0-9]+-\d+", "NFR": r"NFR-(?:ARC|PERF|CAP|AVL|RF|PRV|AI|DAT|UX|MNT|OPS|INT|LIC)-\d+|NFR-SEC-[A-Z]\d+",
            "SIM": r"SIM-[A-Z0-9]+-\d+|\bIT-\d+|CON-\d+", "SYN": r"SYN-[A-Z]+-\d+"}
    dangling = sorted({f"{ident} (in {source})" for owner, pattern in cite.items() for source, body in text.items()
                       for ident in re.findall(pattern, body) if ident not in defined[owner]})
    record(group, "Every requirement ID cited is defined in the document that owns it", not dangling, "; ".join(dangling)[:200])

    # No table is broken and no ID is defined twice.
    broken, repeated = [], []
    for key, body in text.items():
        width, in_code = None, False
        for number, line in enumerate(body.split("\n"), 1):
            if line.startswith("```"):
                in_code = not in_code
            if line.startswith("|") and not in_code:
                cells = line.count("|")
                if width is None:
                    width = cells
                elif cells != width:
                    broken.append(f"{key}:{number}")
            else:
                width = None
        ids = re.findall(r"^\| ((?:FS|NFR|SIM|SYN)-[A-Z0-9]+-[A-Z]?\d+) \|", body, re.M)
        repeated += [f"{key}:{i}" for i in set(ids) if ids.count(i) > 1]
    record(group, "No broken table and no requirement defined twice", not broken and not repeated, ", ".join(broken + repeated)[:160])

    # The integration catalogue lists exactly the connectors in the simulation specification.
    if py:
        inventory = set(re.findall(r"^\| (CON-\d+) \| [A-Z][^|]+\|[^|]+\|[^|]+\| [\d.]+ \|", text["SIM"], re.M))
        script = ("import yaml, sys\nc = yaml.safe_load(open(sys.argv[1]))\nprint(' '.join(s['connector'] + ':' + str(s['wave']) for s in c['systems']))")
        out = run([py, "-c", script, os.path.join(LIB, "K-standards-and-semantics/governance/semantics/integration-catalogue.yaml")])[1]
        catalogue = dict(item.split(":") for item in out.split())
        waves = dict(re.findall(r"^\| (CON-\d+) \|(?:[^|]+\|){5} (\d) \|", text["SIM"], re.M))
        same = set(catalogue) == inventory and all(catalogue[c] == waves.get(c) for c in catalogue)
        record(group, "Integration catalogue matches the connector inventory", same, f"{len(inventory)} connectors")

    # Each connector has a mock, a test scenario and synthetic data.
    connectors = sorted(defined["SIM"] & {f"CON-{n:02d}" for n in range(1, 100)})
    tests = text["SIM"][text["SIM"].index("### 3.6"):text["SIM"].index("## 4. Simulation tenant")]
    gaps = [c for c in connectors if c not in tests] + [c + " (no data)" for c in connectors if c not in text["SYN"]]
    record(group, "Every connector has test scenarios and synthetic data", not gaps, ", ".join(gaps))

    # The library points at the current specification versions.
    current = {name: ".".join(re.search(r"_v(\d+)_(\d+)\.md$", docs[key]).groups())
               for key, name in {"SIM": "Integration Simulation Specification", "SYN": "Synthetic Data Specification"}.items()}
    old = []
    for path in library_files(".md", ".yaml"):
        if path.endswith(("CHANGELOG.md", "FROZEN-INVENTORY.md", "INVENTORY.md")):
            continue
        body = open(path, errors="ignore").read()
        for name, version in current.items():
            old += [f"{os.path.relpath(path, LIB)} cites {name} v{v}" for v in re.findall(re.escape(name) + r" v(\d+\.\d+)", body) if v != version]
    record(group, "The library cites the current specification versions", not old, "; ".join(old)[:200])


# ----------------------------------------------------------------------------- 4. third-party tools

def check_tools(tools, repo):
    group = "6 Tools"
    print("\n6. Do the open-source checkers accept the configs?")
    if not tools or not os.path.isdir(tools):
        record(group, "Third-party checkers", None, "no --tools folder")
        return
    def have(*parts):
        path = os.path.join(tools, *parts)
        return path if os.path.exists(path) else None

    workflows = sorted(glob.glob(os.path.join(LIB, "H-enforcement-configs/github/.github/workflows/*.yml")))
    policy = os.path.join(LIB, "H-enforcement-configs/policy-as-code")

    tool = have("bin", "conftest")
    if tool:
        code, out = run([tool, "verify", "--policy", os.path.join(policy, "policy"), "--no-color"])
        record(group, "Conftest: region policy unit tests", code == 0, last_line(out))
    else:
        record(group, "Conftest: region policy unit tests", None, "not installed")

    tool = have("bin", "actionlint")
    record(group, "actionlint: CI workflows", run([tool, "-no-color"] + workflows)[0] == 0 if tool else None, "" if tool else "not installed")

    tool = have("venv", "bin", "zizmor")
    if tool:
        code, out = run([tool, "--offline", "--no-progress"] + workflows)
        record(group, "zizmor: CI workflow security", code == 0, last_line(out))
    else:
        record(group, "zizmor: CI workflow security", None, "not installed")

    tool = have("venv", "bin", "yamllint")
    if tool and repo:
        code, out = run([tool, "-d", "{extends: relaxed, rules: {line-length: disable}}", "governance", ".github/workflows"], cwd=repo)
        record(group, "yamllint: registers and workflows", "error" not in out, f"{out.count('error')} errors")
    else:
        record(group, "yamllint: registers and workflows", None, "not installed")

    tool = have("venv", "bin", "check-jsonschema")
    if tool and repo:
        registers = {"gates/gate-catalogue": "gate-catalogue", "regulatory/obligations-register": "obligations-register",
                     "semantics/integration-catalogue": "integration-catalogue", "standards/graph-permission-register": "graph-permission-register",
                     "standards/technology-radar": "technology-radar", "standards/licence-consumption-register": "licence-consumption-register",
                     "agentic/agent-inventory": "agent-inventory"}
        failed = [name for path, name in registers.items()
                  if run([tool, "--schemafile", f"governance/schemas/{name}.schema.json", f"governance/{path}.yaml"], cwd=repo)[0] != 0]
        record(group, "check-jsonschema: all seven registers", not failed, ", ".join(failed))
    else:
        record(group, "check-jsonschema: all seven registers", None, "not installed")

    tool = have("bin", "gitleaks")
    if tool and repo:
        code, out = run([tool, "detect", "--no-git", "--source", ".", "--config", ".gitleaks.toml", "--redact", "--no-banner", "--exit-code", "1"], cwd=repo)
        record(group, "Gitleaks: an installed repository is clean", code == 0, last_line(re.sub(r"\x1b\[[0-9;]*m", "", out)))
    else:
        record(group, "Gitleaks: an installed repository is clean", None, "not installed")


# ----------------------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description="Regression and end-to-end test for the governed SDD library.")
    parser.add_argument("--specs", help="folder holding the SRIH specifications")
    parser.add_argument("--tools", help="folder holding locally installed checkers (bin/, venv/)")
    args = parser.parse_args()
    specs = os.path.abspath(args.specs) if args.specs else None
    tools = os.path.abspath(args.tools) if args.tools else None

    py = python_with("yaml", "jsonschema")
    work = tempfile.mkdtemp(prefix="srih-regression-")
    try:
        check_library(py)
        repo = check_install(py, work)
        check_gates_end_to_end(py, repo, specs)
        check_spec_kit(work)
        check_specs(py, specs)
        check_tools(tools, repo)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        for folder in glob.glob(os.path.join(LIB, "**", "__pycache__"), recursive=True):
            shutil.rmtree(folder, ignore_errors=True)

    counts = {outcome: sum(1 for r in RESULTS if r[2] == outcome) for outcome in (PASS, FAIL, SKIP)}
    print(f"\nRESULT: {counts[PASS]} passed, {counts[FAIL]} failed, {counts[SKIP]} skipped")
    for group, name, outcome, detail in RESULTS:
        if outcome == FAIL:
            print(f"  FAILED  {name}  {detail}")
    return 1 if counts[FAIL] else 0


if __name__ == "__main__":
    sys.exit(main())
