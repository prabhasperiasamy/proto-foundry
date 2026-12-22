#!/usr/bin/env python3
"""Compare any prompt-library folder (or unzipped zip) with the core template types of the governed SDD library.

It checks the generic types (folders A to I). The product standards, skills and registers (folders J and K)
are checked by tools/run_regression.py and the governance scripts.

  python3 review_library.py /path/to/your/library [--out library-gap-report.md]

Standard library only. Reads text files; changes nothing.
"""
import argparse, os, re, sys, zipfile, tempfile

TYPES = [
  # (category, item, filename/content keywords, layer)
  ("A Foundation", "System baseline (boundaries, stop rules, human-reserved decisions)", ["system", "baseline", "guardrail"], "guide"),
  ("A Foundation", "Repo instructions (AGENTS.md / copilot-instructions / CLAUDE.md)", ["agents.md", "copilot-instructions", "claude.md"], "guide"),
  ("A Foundation", "Path-specific instructions (security, data, infra, tests, API, UI)", [".instructions.md", "applyto"], "guide"),
  ("A Foundation", "Context and source handling (approved versions, untrusted content)", ["source", "context", "injection", "untrusted"], "guide"),
  ("A Foundation", "Tool, MCP and data handling", ["mcp", "tool use", "data handling", "allowlist"], "guide"),
  ("A Foundation", "Output and evidence conventions (status block)", ["status", "evidence", "output convention"], "guide"),
  ("B Roles", "Intake / baseline curator", ["intake", "baseline"], "guide"),
  ("B Roles", "Constitution role", ["constitution"], "guide"),
  ("B Roles", "Specify role", ["specify", "spec-author", "spec author"], "guide"),
  ("B Roles", "Clarify role", ["clarif"], "guide"),
  ("B Roles", "Plan / architect role", ["plan", "architect"], "guide"),
  ("B Roles", "Checklist (requirements quality) role", ["checklist"], "guide"),
  ("B Roles", "Tasks role", ["tasks", "task-planner", "task planner"], "guide"),
  ("B Roles", "Analyze (consistency) role", ["analy"], "guide"),
  ("B Roles", "Implement role", ["implement"], "guide"),
  ("B Roles", "Converge role", ["converge"], "guide"),
  ("B Roles", "Release / handover role", ["release", "handover"], "guide"),
  ("B Roles", "Defect triage role", ["defect", "triage"], "guide"),
  ("C Stage overlays", "Spec Kit preset manifest (preset.yml)", ["preset.yml"], "enforce-light"),
  ("C Stage overlays", "Wrapped commands using {CORE_TEMPLATE}", ["{core_template}"], "guide"),
  ("D Artifacts", "Baseline manifest with hashes", ["manifest"], "evidence"),
  ("D Artifacts", "Traceability matrix", ["traceab"], "evidence"),
  ("D Artifacts", "ADR template", ["adr", "architecture decision"], "evidence"),
  ("D Artifacts", "Threat model", ["threat"], "evidence"),
  ("D Artifacts", "NFR verification plan", ["nfr"], "evidence"),
  ("D Artifacts", "Test strategy", ["test strategy", "test-strategy"], "evidence"),
  ("D Artifacts", "User acceptance record", ["uat", "user acceptance"], "evidence"),
  ("E Reviews", "Independent spec review", ["spec-review", "spec review"], "guide"),
  ("E Reviews", "Architecture / plan review", ["architecture-plan-review", "architecture review", "plan review"], "guide"),
  ("E Reviews", "Security review", ["security review", "security-threat-review", "security-review"], "guide"),
  ("E Reviews", "Code review", ["code-review", "code review"], "guide"),
  ("E Reviews", "Test adequacy review", ["test-adequacy", "test adequacy"], "guide"),
  ("E Reviews", "Drift review", ["drift"], "guide"),
  ("E Reviews", "Baseline / constitution review", ["baseline-constitution-review", "constitution review"], "guide"),
  ("E Reviews", "Change impact review", ["change-impact", "change impact"], "guide"),
  ("F Gates", "Gate checklists (G0..G7 or equivalent)", ["gate"], "evidence"),
  ("F Gates", "Approval record bound to content (hash)", ["approval record", "approval-record", "sha256", "sha-256"], "evidence"),
  ("F Gates", "Decision log", ["decision log", "decision-log"], "evidence"),
  ("F Gates", "Waiver / exception", ["waiver", "exception"], "evidence"),
  ("F Gates", "Change request after approval", ["change request", "change-request"], "evidence"),
  ("F Gates", "Audit and evidence summary", ["audit"], "evidence"),
  ("G Control", "Stop and escalate", ["stop", "escalat"], "guide"),
  ("G Control", "Retry limit / failure loop", ["retry"], "guide"),
  ("G Control", "Rollback", ["rollback"], "guide"),
  ("G Control", "Session handoff / context refresh", ["handoff", "hand-off", "context refresh", "context-refresh"], "guide"),
  ("G Control", "Security or data incident", ["incident"], "guide"),
  ("G Control", "Delegation and subagent results", ["delegat", "subagent"], "guide"),
  ("G Control", "Resume after stop", ["resume"], "guide"),
  ("H Enforcement", "Agent permissions (e.g. .claude/settings.json deny rules)", ["settings.json", "\"deny\""], "enforce"),
  ("H Enforcement", "Blocking hooks (PreToolUse or similar)", ["pretooluse", "hooks"], "enforce"),
  ("H Enforcement", "CODEOWNERS", ["codeowners"], "enforce"),
  ("H Enforcement", "CI gate workflow", ["workflows/", "on:\n  pull_request", "pull_request:"], "enforce"),
  ("H Enforcement", "Gate / traceability scripts", ["check_gate", "check_traceability", "gate check"], "enforce"),
  ("H Enforcement", "Spec Kit extension hooks (extension.yml)", ["extension.yml", "before_implement"], "enforce-light"),
  ("H Enforcement", "Spec Kit workflow with human gates", ["type: gate"], "enforce-light"),
  ("H Enforcement", "Branch protection / ruleset", ["ruleset", "branch protection"], "enforce"),
  ("I Prompt governance", "Prompt registry with versions and owners", ["registry"], "evidence"),
  ("I Prompt governance", "Prompt change control", ["change control", "change-control"], "evidence"),
  ("I Prompt governance", "Prompt evals incl. red-team", ["eval", "red-team", "red team"], "evidence"),
]
# Keys that prove the item exists when found inside a file's content (not just its name)
CONTENT_MARKERS = {"{core_template}", "type: gate", "\"deny\"", "pretooluse", "pull_request:", "applyto", "before_implement"}
SECTIONS = {
  "Purpose": r"^#+\s*(purpose|mission|objective|role)",
  "Inputs": r"^#+\s*(inputs?|context|sources)",
  "Rules": r"^#+\s*(rules|boundaries|constraints|instructions|checks|steps|workflow|governance)",
  "Stop conditions": r"(stop condition|^#+\s*stop|escalat|when to stop)",
  "Output": r"^#+\s*(output|deliverable|result)",
  "Human gate": r"(human gate|approv|human review|sign-off|signoff)",
}
STAGES = ["constitution", "specify", "clarify", "plan", "checklist", "tasks", "analyze", "implement", "converge"]
TEXT_EXT = (".md", ".yml", ".yaml", ".json", ".txt", ".py", ".sh", ".toml", "")


def load(root):
    files = {}
    for d, _, fs in os.walk(root):
        if ".git" in d.split(os.sep):
            continue
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root)
            if os.path.splitext(f)[1].lower() in TEXT_EXT or f == "CODEOWNERS":
                try:
                    files[rel] = open(p, errors="ignore").read()
                except Exception:
                    pass
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--out", default="library-gap-report.md")
    a = ap.parse_args()
    root = a.path
    if root.endswith(".zip"):
        tmp = tempfile.mkdtemp()
        zipfile.ZipFile(root).extractall(tmp)
        root = tmp
    if not os.path.isdir(root):
        sys.exit(f"Not a folder or zip: {a.path}")
    files = load(root)
    blob = {k: (k.lower() + "\n" + v.lower()) for k, v in files.items()}

    rows, missing = [], []
    for cat, item, keys, layer in TYPES:
        hits = [k for k, t in blob.items() if any(x in t for x in keys)]
        name_hits = [k for k in hits if any(x in k.lower() for x in keys)]
        best = name_hits or hits
        strong = [k for k in hits if any(x in blob[k] for x in keys if x in CONTENT_MARKERS)]
        status = "Found" if (name_hits or strong) else ("Mentioned only" if hits else "Missing")
        best = name_hits or strong or hits
        rows.append((cat, item, layer, status, ", ".join(best[:2])))
        if status != "Found":
            missing.append((cat, item, layer, status))

    stage_rows = []
    for s in STAGES:
        n = sum(1 for k, t in blob.items() if s in t)
        stage_rows.append((s, n))

    # Only agent-facing prompts are checked; fill-in artifact templates are skipped.
    prompt_rx = re.compile(r"(agent|prompt|instruction|commands/|system|role|review|stop|handoff|rollback|retry|incident|context|escalat|conflict|scope-change|output)", re.I)
    skip_rx = re.compile(r"(readme|changelog|template|checklist|manifest|matrix|registry|standard|change-control|runbook|gate-model|traceability-model)", re.I)
    prompt_files = [k for k in files if k.endswith(".md") and prompt_rx.search(k) and not skip_rx.search(k)]
    sec_rows = []
    for k in sorted(prompt_files):
        t = files[k]
        thin = k.endswith(".instructions.md") or "commands/" in k or ".claude/agents/" in k or k.endswith(("copilot-instructions.md", "CLAUDE.md"))
        need = ["Rules", "Stop conditions"] if thin else list(SECTIONS)
        have = [s for s in need if re.search(SECTIONS[s], t, re.I | re.M)]
        ver = bool(re.search(r"version\s*[:=]", t, re.I))
        sec_rows.append((k, f"{len(have)}/{len(need)}", [s for s in need if s not in have], ver))

    reviewer_edit = [k for k, t in files.items() if re.search(r"review", k, re.I) and re.search(r"tools:.*\b(edit|write|execute)\b", t, re.I)]
    enforce_found = sum(1 for r in rows if r[2] == "enforce" and r[3] == "Found")
    enforce_total = sum(1 for r in TYPES if r[3] == "enforce")
    found = sum(1 for r in rows if r[3] == "Found")

    L = [f"# Library gap report", f"Folder: `{a.path}` — {len(files)} text files, {len(prompt_files)} prompt files", "",
         f"**Coverage:** {found}/{len(TYPES)} template types found. **Enforcement:** {enforce_found}/{enforce_total} enforced guardrails found.", ""]
    if enforce_found < enforce_total:
        L.append("> Prompts alone are advice. Missing enforcement items mean an agent can still skip a gate.\n")
    L += ["## Template types", "| Category | Item | Layer | Status | Example file |", "|---|---|---|---|---|"]
    L += [f"| {c} | {i} | {l} | {s} | {e} |" for c, i, l, s, e in rows]
    L += ["", "## Spec Kit stage coverage (files mentioning each stage)", "| Stage | Files |", "|---|---|"]
    L += [f"| {s} | {n}{' ⚠' if n == 0 else ''} |" for s, n in stage_rows]
    L += ["", "## Prompt structure check (full prompts need Purpose, Inputs, Rules, Stop conditions, Output, Human gate; path rules and stage overlays need Rules and Stop conditions)",
          "| File | Sections found | Missing | Version header |", "|---|---|---|---|"]
    L += [f"| {k} | {n} | {', '.join(m) or '—'} | {'yes' if v else 'no'} |" for k, n, m, v in sec_rows]
    L += ["", "## Builder / reviewer separation"]
    L.append("Reviewer files with edit or shell tools: " + (", ".join(reviewer_edit) if reviewer_edit else "none found ✔"))
    L += ["", "## Gaps to close (priority: enforce → evidence → guide)"]
    order = {"enforce": 0, "enforce-light": 1, "evidence": 2, "guide": 3}
    for c, i, l, s in sorted(missing, key=lambda x: order[x[2]]):
        L.append(f"- [{l}] {c}: {i} — {s}")
    open(a.out, "w").write("\n".join(L) + "\n")
    print(f"Wrote {a.out}: {found}/{len(TYPES)} types found, {enforce_found}/{enforce_total} enforcement items, {len(missing)} gaps")


if __name__ == "__main__":
    main()
