#!/usr/bin/env python3
"""Gate checker for governed SDD (v2.8.5).

Copy to governance/scripts/check_gate.py in the product repo.

Checks that a human approval record exists for a gate, is not from a bot or the
PR author, and that every approved file still has the SHA-256 recorded at
approval time (stale approvals fail). Uses PyYAML when it is installed and a small
built-in reader when it is not, so the check runs on any python3.

For tasks.md the hash ignores whether a task box is ticked: `- [x] T001` and
`- [ ] T001` hash the same, so ticking completed tasks during implement does not
make G4 stale. Any other change to tasks.md (wording, added or removed tasks,
an appended Convergence phase) still does.

Single approver. Normally the author of a pull request cannot approve the gates in it.
A project with one person in every role records a waiver in
governance/decisions/single-approver-waiver.yaml. While that waiver names the approver
and has not expired, that one person may approve their own pull request.

Examples
  check_gate.py --hash specs/001-x/spec.md
  check_gate.py --gate G0 --gate G1
  check_gate.py --feature 001 --gate G4          # also checks G0..G3 (chain)
  check_gate.py --baseline                       # verify baseline manifest hashes
  check_gate.py --ci --base origin/main --pr-author alice
"""
import argparse, datetime, glob, hashlib, json, os, re, subprocess, sys

try:
    import yaml
except ImportError:   # optional: approval records and waivers are simple enough to read without it
    yaml = None

ROOT = os.getcwd()
APPROVALS = "governance/approvals"
MANIFEST = "governance/baseline/BASELINE-MANIFEST.md"
PROJECT_GATES = ["G0", "G1"]
ORDER = ["G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]
OK_DECISIONS = {"approved", "approved-with-conditions"}
# Accounts that must never approve. Extend for your org's bot and agent accounts.
BOT_PAT = re.compile(r"(\[bot\]$|^bot$|copilot|claude|agent|github-actions)", re.I)


TICK = re.compile(rb"^(\s*[-*]\s*\[)[xX](\])", re.M)
WAIVER = "governance/decisions/single-approver-waiver.yaml"


def single_approver_waiver():
    """Return the waiver that lets one named person approve their own work, or None.
    A waiver counts only while it names an approver and its expiry date has not passed."""
    path = os.path.join(ROOT, WAIVER)
    if not os.path.exists(path):
        return None
    try:
        waiver = read_record(path)
    except Exception:
        return None
    expires = str(waiver.get("expires") or "")
    if not waiver.get("approver_github") or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", expires):
        return None
    if expires < datetime.date.today().isoformat():
        return None
    return waiver


def may_approve_own_work(who):
    waiver = single_approver_waiver()
    return bool(waiver) and str(waiver["approver_github"]).lower() == who.lower()


DELEGATION = "governance/decisions/agent-delegation.yaml"


def is_delegated_agent(who):
    """True while the product owner's written delegation (DLG-001) names this agent login and its
    expiry date has not passed. Lets the coordinator agent record gate decisions in an agreed window."""
    path = os.path.join(ROOT, DELEGATION)
    if not os.path.exists(path):
        return False
    try:
        rec = read_record(path)
    except Exception:
        return False
    expires = str(rec.get("expires") or "")
    if not rec.get("delegate_github") or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", expires):
        return False
    if expires < datetime.date.today().isoformat():
        return False
    return str(rec["delegate_github"]).lower() == who.lower()


def _scalar(value):
    """Turn the text after `key:` into a value: drop a trailing comment and the quotes."""
    value = value.strip()
    if value.startswith('"'):
        try:
            return json.loads(value)
        except ValueError:
            return value.strip('"')
    value = value.split(" #")[0].strip()
    return value.strip("'")


def read_record(path):
    """Read an approval record or a waiver. Without PyYAML this understands only what those
    files use: top-level `key: value` lines and the `artifacts:` list of path and sha256 pairs."""
    if yaml:
        return yaml.safe_load(open(path)) or {}
    record, artifacts, in_artifacts = {}, [], False
    for raw in open(path):
        line = raw.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        text = line.strip()
        if line[0] not in " \t":                      # a top-level key
            key, _, value = text.partition(":")
            in_artifacts = key.strip() == "artifacts"
            if not in_artifacts:
                record[key.strip()] = _scalar(value)
        elif in_artifacts:                            # an entry in the artifacts list
            if text.startswith("- "):
                artifacts.append({})
                text = text[2:]
            key, _, value = text.partition(":")
            if artifacts:
                artifacts[-1][key.strip()] = _scalar(value)
    record["artifacts"] = artifacts
    return record


def sha256(path):
    """SHA-256 of a file. For tasks.md, task tick state is ignored (see module docstring)."""
    data = open(path, "rb").read()
    if os.path.basename(path) == "tasks.md":
        data = TICK.sub(rb"\1 \2", data)
    return hashlib.sha256(data).hexdigest()


def active_feature():
    """The feature Spec Kit is working on, from its own pointer, or None."""
    env = os.environ.get("SPECIFY_FEATURE_DIRECTORY")
    if env:
        return os.path.basename(env.rstrip("/"))
    fj = os.path.join(ROOT, ".specify", "feature.json")
    if os.path.exists(fj):
        data = json.load(open(fj))
        for k in ("feature_directory", "featureDirectory", "directory", "path", "feature"):
            if isinstance(data.get(k), str):
                return os.path.basename(data[k].rstrip("/"))
    return None


def resolve_feature(feature):
    """Return the feature folder name, like '001-name'. Accepts Spec Kit's number ('001'), the
    folder name, or a backlog id such as 'F-001' or 'F-1'. With nothing given, or nothing that
    matches a folder, it falls back to the feature Spec Kit says is active."""
    if not feature:
        return active_feature()
    backlog_id = re.fullmatch(r"[A-Za-z]+-?(\d+)", feature)       # F-001 -> 001
    wanted = f"{int(backlog_id.group(1)):03d}" if backlog_id else feature
    matches = sorted(glob.glob(os.path.join(ROOT, "specs", f"{wanted}*")))
    if matches:
        return os.path.basename(matches[0])
    return active_feature() or feature


def record_path(gate, feature):
    scope = "project" if gate in PROJECT_GATES else feature
    return os.path.join(ROOT, APPROVALS, scope or "<no-feature>", f"{gate}.yaml")


def check_record(gate, feature, pr_author=None):
    problems = []
    p = record_path(gate, feature)
    rel = os.path.relpath(p, ROOT)
    if gate not in PROJECT_GATES and not feature:
        return [f"{gate}: no active feature; pass --feature"]
    if not os.path.exists(p):
        return [f"{gate}: no approval record at {rel}"]
    try:
        rec = read_record(p)
    except Exception as e:   # any parse failure means the record cannot be trusted
        return [f"{gate}: approval record is not valid YAML ({e})"]
    if rec.get("gate") != gate:
        problems.append(f"{gate}: record says gate={rec.get('gate')!r}")
    if str(rec.get("decision", "")).lower() not in OK_DECISIONS:
        problems.append(f"{gate}: decision is {rec.get('decision')!r}, not approved")
    who = str(rec.get("approver_github") or "")
    if not rec.get("approver") or not who:
        problems.append(f"{gate}: approver name and approver_github are required")
    elif BOT_PAT.search(who) and not is_delegated_agent(who):
        problems.append(f"{gate}: approver '{who}' looks like a bot or agent account")
    if pr_author and who and who.lower() == pr_author.lower() and not may_approve_own_work(who):
        problems.append(f"{gate}: approver '{who}' is the PR author (builder cannot approve; "
                        f"a one-person project needs {WAIVER})")
    arts = rec.get("artifacts") or []
    if not arts:
        problems.append(f"{gate}: no artifacts listed; approval is not bound to content")
    for a in arts:
        path, want = a.get("path"), str(a.get("sha256", ""))
        full = os.path.join(ROOT, path or "")
        if not path or not os.path.isfile(full):
            problems.append(f"{gate}: approved file missing: {path}")
        elif sha256(full) != want:
            problems.append(f"{gate}: STALE — {path} changed after approval (re-approve or raise a CR)")
    return problems


def check_baseline():
    if not os.path.exists(MANIFEST):
        return [f"baseline manifest missing: {MANIFEST}"]
    problems, rows = [], 0
    for line in open(MANIFEST):
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if len(cells) < 6 or not re.fullmatch(r"[0-9a-f]{64}", cells[-1] or ""):
            continue
        rows += 1
        path, want = cells[1], cells[-1]
        if not os.path.isfile(path):
            problems.append(f"baseline file missing: {path}")
        elif sha256(path) != want:
            problems.append(f"baseline STALE: {path} differs from manifest hash")
    if rows == 0:
        problems.append("baseline manifest has no rows with a SHA-256 value")
    return problems


def required_gates(gate, chain):
    if not chain:
        return [gate]
    return ORDER[: ORDER.index(gate) + 1]


def ci_required(base):
    """Work out which gate each changed feature needs before this PR can merge."""
    try:
        out = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"],
                             capture_output=True, text=True, check=True).stdout.split()
    except Exception as e:
        sys.exit(f"git diff failed: {e}")
    need = {}
    changed_approvals = {f for f in out if f.startswith(APPROVALS)}
    branch = os.environ.get("GITHUB_HEAD_REF") or subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()
    m = re.match(r"(\d{3})-", branch or "")
    branch_feature = resolve_feature(m.group(1)) if m else None

    def bump(feat, gate):
        if feat is None:
            feat = "__project__"
        if ORDER.index(gate) > ORDER.index(need.get(feat, "G0")) or feat not in need:
            need[feat] = gate

    for f in out:
        if f.startswith(APPROVALS) or f.startswith("governance/decisions"):
            continue  # approval records are validated one by one in main(); decisions are controlled by CODEOWNERS
        sm = re.match(r"specs/([^/]+)/(.+)", f)
        if sm:
            feat, name = sm.group(1), sm.group(2)
            if name == "spec.md":
                bump(feat, "G1")
            elif name.startswith(("plan", "research", "data-model", "contracts", "quickstart", "checklists", "threat-model")):
                bump(feat, "G2")
            elif name.startswith("tasks"):
                bump(feat, "G3")
            continue
        if f.startswith((".specify/memory/constitution",)):
            bump(None, "G0")
        elif f.startswith(("src/", "tests/", "infra/", "app/", "lib/", "apps/", "services/", "connectors/", "packages/",
                           "contracts/", "solutions/", "reporting/", "warehouse/", "mocks/", "data/", "scenarios/",
                           "proxy/", "pipeline/", "tenant/", "docs/architecture/")):
            bump(branch_feature or "<unknown-feature>", "G4")
    return need, changed_approvals


# Which gate approved each artifact. If the artifact changes after that gate was approved, the approval is stale.
APPROVED_AT = [("spec.md", "G2"), ("plan", "G3"), ("research", "G3"), ("data-model", "G3"), ("contracts", "G3"),
               ("threat-model", "G3"), ("architecture", "G3"), ("cost-model", "G3"), ("tasks", "G4")]


def changed_records_and_stale(base, pr_author):
    """In CI: validate every approval record this pull request adds or changes, and report any
    existing approval that an edit in this pull request has made stale."""
    try:
        out = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"],
                             capture_output=True, text=True, check=True).stdout.split()
    except Exception as e:
        return [f"git diff failed: {e}"]
    problems, checked = [], set()
    for f in out:
        m = re.match(rf"{APPROVALS}/([^/]+)/(G[0-7])\.yaml$", f)
        if m and os.path.exists(f):                            # a record added or changed here: check it fully
            scope, gate = m.group(1), m.group(2)
            checked.add((scope, gate))
            problems += check_record(gate, None if scope == "project" else scope, pr_author)
    for f in out:
        m = re.match(r"specs/([^/]+)/(.+)", f)
        if not m:
            continue
        feature, name = m.group(1), m.group(2)
        gate = next((g for prefix, g in APPROVED_AT if name.startswith(prefix)), None)
        if gate and (feature, gate) not in checked and os.path.exists(record_path(gate, feature)):
            stale = [p for p in check_record(gate, feature) if "STALE" in p]
            problems += stale                                  # edited after approval, with no new approval in this PR
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", action="append", default=[])
    ap.add_argument("--feature")
    ap.add_argument("--no-chain", action="store_true", help="check only the named gate(s)")
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--hash", nargs="+")
    ap.add_argument("--ci", action="store_true")
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--pr-author")
    a = ap.parse_args()

    if a.hash:
        for p in a.hash:
            print(f"{sha256(p)}  {p}")
        return 0

    problems = []
    if a.baseline:
        problems += check_baseline()

    if a.ci:
        need, changed_approvals = ci_required(a.base)
        problems += changed_records_and_stale(a.base, a.pr_author)
        if not need:
            print("No gated paths changed.")
        for feat, gate in need.items():
            if feat == "<unknown-feature>":
                problems.append("Code changed but branch name does not start with a feature number (NNN-...)")
                continue
            f = None if feat == "__project__" else feat
            print(f"Changed {feat}: requires {gate} and earlier gates")
            for g in required_gates(gate, True):
                if g in PROJECT_GATES or f:
                    rel = os.path.relpath(record_path(g, f), ROOT)
                    # builder-cannot-approve applies to approval records added or changed in this PR
                    author = a.pr_author if rel in changed_approvals else None
                    problems += check_record(g, f, author)
    else:
        feature = resolve_feature(a.feature)
        seen = []
        for gate in a.gate:
            if gate not in ORDER:
                problems.append(f"unknown gate {gate}")
                continue
            for g in required_gates(gate, not a.no_chain):
                if g not in seen:
                    seen.append(g)
                    problems += check_record(g, feature, a.pr_author if g == gate else None)

    if problems:
        print("GATE CHECK FAILED")
        for p in problems:
            print(f"  ✘ {p}")
        print("Agents: stop and report (G01). Humans: approve, re-approve, or raise a change request.")
        return 1
    waiver = single_approver_waiver()
    if waiver:
        print(f"NOTE: single-approver waiver {waiver.get('id', '')} is in force for "
              f"{waiver['approver_github']} until {waiver['expires']}.")
    print("GATE CHECK PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
