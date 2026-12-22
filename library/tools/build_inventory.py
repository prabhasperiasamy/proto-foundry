#!/usr/bin/env python3
"""Rebuild INVENTORY.md and MANIFEST.json for this library, or check they are current.

  python3 tools/build_inventory.py            # rewrite both files
  python3 tools/build_inventory.py --check    # exit 1 if a file was added, removed or changed

Standard library only. Run from the library root. `--check` is the freeze check:
any difference means the frozen inventory has drifted and needs change control.
"""
import argparse, hashlib, json, os, re, sys

VERSION = "2.8.12"
SKIP_DIRS = {".git", "__pycache__"}
SKIP_FILES = {".DS_Store", "MANIFEST.json", "INVENTORY.md"}
# Purpose for files that carry no Purpose section, description or heading of their own.
FIXED = {
    "00-governance/FROZEN-INVENTORY.md": "Freeze record: the decision, the template types, the counts and the rules for changing them.",
    "00-governance/PROMPT-REGISTRY.yaml": "Single list of every prompt asset with owner, version, status and linked eval cases.",
    "C-speckit-preset-governed-sdd/templates/checklist-template-governance.md": "Governance section appended to the core checklist template.",
    "C-speckit-preset-governed-sdd/templates/constitution-template-governance.md": "Governance section appended to the core constitution template.",
    "C-speckit-preset-governed-sdd/templates/plan-template-governance.md": "Governance sections appended to the core plan template.",
    "C-speckit-preset-governed-sdd/templates/spec-template-governance.md": "Governance sections appended to the core spec template.",
    "C-speckit-preset-governed-sdd/templates/tasks-template-governance.md": "Governance sections appended to the core tasks template.",
    "F-human-gates-and-approvals/F11-approval-record.yaml": "Approval record a human approver commits; binds the decision to file hashes.",
    "H-enforcement-configs/claude-code/.claude/hooks/guard_bash.py": "Blocks risky shell commands (force push, merge, infra apply, writes to human-owned files).",
    "H-enforcement-configs/claude-code/.claude/hooks/protect_paths.py": "Blocks agent edits to human-owned files.",
    "H-enforcement-configs/claude-code/.claude/hooks/protected_paths.py": "The one list of human-owned paths, shared by the hooks and the CI job.",
    "tools/run_regression.py": "End-to-end regression: library, install, gates, Spec Kit, specifications and tools.",
    "00-governance/readiness-test-report.md": "Readiness test of 30 Nov 2026: what was run, the results, requirement coverage and the gaps that remain.",
    "H-enforcement-configs/claude-code/.claude/settings.json": "Claude Code permission rules (deny, ask, allow) and hook registration.",
    "H-enforcement-configs/claude-code/CLAUDE.md": "Claude Code entry file; imports AGENTS.md and the A1, A4, A6 baseline.",
    "H-enforcement-configs/github/.github/CODEOWNERS": "Human owners per path; needs 'Require review from Code Owners' in the branch ruleset.",
    "H-enforcement-configs/github/.github/pull_request_template.md": "Pull request template carrying the G5 evidence fields.",
    "H-enforcement-configs/github/.github/workflows/sdd-gates.yml": "CI job: baseline hashes, gate approvals, traceability and protected-file checks.",
    "H-enforcement-configs/governance-scripts/check_gate.py": "Checks a human approval record exists, is not a bot or the PR author, and is not stale.",
    "H-enforcement-configs/governance-scripts/check_traceability.py": "Checks every requirement ID in spec.md has tasks and, from implement on, tests.",
    "H-enforcement-configs/mcp-allowlist.yaml": "MCP servers agents may use, read-only by default; owned by the security lead.",
    "J-agentic-harness/.specify/memory/constitution.md": "Constitution draft: product principles, nine agentic-harness articles and amendment rules.",
    "J-agentic-harness/README.md": "What goes in the constitution versus separate files, and where each harness component lives.",
    "J-agentic-harness/governance/harness/skill-template/SKILL.md": "Starting template for a new skill; kept outside the skills folder so validators do not read it as a skill.",
    "H-enforcement-configs/governance-scripts/check_skills.py": "Checks every skill against the Agent Skills specification and requires a test case and a register entry.",
    "H-enforcement-configs/governance-scripts/check_registers.py": "Validates the governance registers against their JSON Schemas and checks the links between them.",
    "H-enforcement-configs/governance-scripts/test_hooks.py": "Unit tests for the guardrail hooks, using crafted tool-call payloads.",
    "H-enforcement-configs/copilot/.github/hooks/governance.json": "Copilot hooks file: runs the preToolUse guardrail script.",
    "H-enforcement-configs/copilot/.github/hooks/copilot_pre_tool_use.py": "Copilot preToolUse hook: applies the same three guardrails as Claude Code. Not yet run inside Copilot.",
    "H-enforcement-configs/policy-as-code/.gitleaks.toml": "Gitleaks rules: secrets, and no real mail domain in test data.",
    "H-enforcement-configs/policy-as-code/.spectral.yaml": "Spectral ruleset for API contracts: data class, problem details, security.",
    "H-enforcement-configs/policy-as-code/.dependency-cruiser.cjs": "Architecture boundary rules for the TypeScript code.",
    "H-enforcement-configs/policy-as-code/policy/residency.rego": "Conftest policy: infrastructure in Australian regions only.",
    "H-enforcement-configs/policy-as-code/policy/residency_test.rego": "Unit tests for the residency policy.",
    "H-enforcement-configs/github/.github/workflows/harness-quality.yml": "CI job for the harness itself: skills, registers, hooks, workflow lint, secrets, contracts, layering, region policy.",
    "K-standards-and-semantics/governance/agentic/harness-tooling-matrix.yaml": "Which open-source tool creates, validates, tests, scans and packages each harness file, and its adoption status.",
    "J-agentic-harness/governance/harness/glossary.yaml": "Approved business terms, relationships, enumerations and interpretation decisions.",
    "J-agentic-harness/governance/harness/context-manifest.yaml": "What each stage may load.",
    "J-agentic-harness/governance/harness/tool-policy.yaml": "Tool permissions and session limits by role; the source of truth for tool access.",
    "J-agentic-harness/governance/harness/memory-policy.yaml": "Memory locations, retention and what agent memory may hold.",
    "H-enforcement-configs/claude-code/.claude/hooks/guard_content.py": "Blocks secrets, browser-side secrets and non-Australian regions at write time.",
    "H-enforcement-configs/governance-scripts/check_residency.py": "Fails CI on a non-Australian region in infrastructure code; reports unrecorded processing locations.",
    "H-enforcement-configs/governance-scripts/check_graph_scopes.py": "Fails CI on a Microsoft Graph scope that is not approved in the permission register.",
    "00-governance/pack-alignment-review.md": "Stress test of the library against the Governance Pack v2: coverage, conflicts with the baseline, and gaps that remain.",
    "K-standards-and-semantics/README.md": "What the standards, semantics and agentic governance folder holds and how to use it.",
    "K-standards-and-semantics/governance/gates/gate-catalogue.yaml": "Every gate control with pass rule, evidence, owner and where it is enforced.",
    "K-standards-and-semantics/governance/regulatory/obligations-register.yaml": "Regulatory obligations with applicability, requirement IDs, gates and evidence; all proposed until confirmed.",
    "K-standards-and-semantics/governance/standards/README.md": "Index of the standards, their rule prefixes and owners, and the proposed repository layout.",
    "K-standards-and-semantics/governance/standards/technology-radar.yaml": "Approved, trial, hold and banned technology, with allowed Azure regions.",
    "K-standards-and-semantics/governance/standards/graph-permission-register.yaml": "Every Microsoft Graph and API permission with reason, type, approver and status.",
    "K-standards-and-semantics/governance/standards/licence-consumption-register.yaml": "Every licence and usage charge the design depends on.",
    "K-standards-and-semantics/governance/semantics/integration-catalogue.yaml": "Every system the hub connects to: pattern, auth, data classes, residency, simulation mode and status.",
    "K-standards-and-semantics/governance/semantics/system-of-record-matrix.yaml": "Which system is the master for each kind of data.",
    "K-standards-and-semantics/governance/agentic/agent-inventory.yaml": "Agents, models, MCP servers and extensions used for development, with processing location.",
    "J-agentic-harness/.github/skills/readable-code/assets/eslint-readability.config.mjs": "Starter lint rules for the code readability standard.",
    "I-prompt-evaluation/eval-cases.yaml": "Golden and red-team cases, linked to prompts in the registry.",
    "tools/build_inventory.py": "Rebuilds INVENTORY.md and MANIFEST.json; `--check` detects drift from the frozen inventory.",
    "tools/install_into_repo.py": "Copies the library into a product repo per the README table and creates the starter folders; never overwrites without --force.",
    "tools/review_library.py": "Compares any prompt folder with this library's template types and reports gaps.",
}


def files(root):
    out = []
    for d, dirs, fs in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(fs):
            if f in SKIP_FILES or f.endswith(".pyc"):
                continue
            out.append(os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/"))
    return sorted(out)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def purpose(rel, root):
    if rel in FIXED:
        return FIXED[rel]
    if "/evals/" in rel:   # skill test cases have no heading of their own
        return "Skill test case (" + rel.split("/evals/")[1].split("/")[0] + ")."
    if rel.endswith(".schema.json"):
        return "JSON Schema for the " + os.path.basename(rel).replace(".schema.json", "") + " register."
    text = open(os.path.join(root, rel), errors="ignore").read()
    m = re.search(r"^## Purpose\s*\n+(.+)$", text, re.M)
    if m:
        return m.group(1).strip()
    m = re.search(r'^\s*description:\s*"?(.+?)"?\s*$', text, re.M)
    if m:
        return m.group(1).strip()
    m = re.search(r"^# (.+)$", text, re.M)
    return m.group(1).strip() if m else ""


def build(root):
    fl = files(root)
    rows = ["# Inventory — every file and its purpose", "",
            f"Library version {VERSION}. Generated by `tools/build_inventory.py`; do not edit by hand.",
            "The list of files is frozen — see `00-governance/FROZEN-INVENTORY.md`.", "",
            "| File | Purpose |", "|---|---|"]
    rows += [f"| `{f}` | {purpose(f, root).replace('|', '/')} |" for f in fl]
    inv = "\n".join(rows) + "\n"
    man = json.dumps({"library": "speckit-governed-sdd-library", "version": VERSION, "inventory_status": "frozen",
                      "file_count": len(fl), "files": {f: sha(os.path.join(root, f)) for f in fl}}, indent=1) + "\n"
    return inv, man


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    inv, man = build(root)
    ip, mp = os.path.join(root, "INVENTORY.md"), os.path.join(root, "MANIFEST.json")
    if a.check:
        try:
            old = json.load(open(mp)).get("files", {})
        except Exception:
            old = {}
        new = json.loads(man)["files"]
        added = sorted(set(new) - set(old)); removed = sorted(set(old) - set(new))
        changed = sorted(f for f in new if f in old and new[f] != old[f])
        if added or removed or changed:
            print("INVENTORY DRIFT — the library differs from the frozen manifest")
            for label, items in (("added", added), ("removed", removed), ("changed", changed)):
                for f in items:
                    print(f"  {label}: {f}")
            print("Use 00-governance/prompt-change-control.md, then re-run without --check.")
            return 1
        print(f"INVENTORY MATCHES MANIFEST ({len(new)} files)")
        return 0
    open(ip, "w").write(inv)
    open(mp, "w").write(man)
    print(f"Wrote INVENTORY.md and MANIFEST.json ({json.loads(man)['file_count']} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
