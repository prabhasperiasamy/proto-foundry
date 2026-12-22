#!/usr/bin/env python3
"""Copy this library into a product repo, following the table in README.md.

  python3 tools/install_into_repo.py --target /path/to/product-repo --dry-run
  python3 tools/install_into_repo.py --target /path/to/product-repo

Run by a person, not an agent. Standard library only. It copies files and creates
the starter folders; it does not run `specify`, change git, or touch GitHub settings.
An existing file is never overwritten unless you pass --force. The steps it cannot
do for you are printed at the end.
"""
import argparse, glob, os, shutil, sys

LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (source glob relative to the library, destination folder relative to the repo, optional new name)
COPY = [
    ("A-foundation-instructions/A2-AGENTS.md", ".", "AGENTS.md"),
    ("A-foundation-instructions/A[1456]-*.md", "governance/prompts", None),
    ("A-foundation-instructions/A3-path-instructions/*", ".github/instructions", None),
    ("B-stage-role-agents/*", ".github/agents", None),
    ("B-stage-role-agents/*", "governance/prompts", None),
    ("E-independent-review-prompts/*", ".github/prompts", None),
    ("E-independent-review-prompts/*", "governance/prompts/reviews", None),
    ("I-prompt-evaluation/I01-*", ".github/prompts", None),
    ("I-prompt-evaluation/I01-*", "governance/prompts/reviews", None),
    ("G-harness-control-prompts/*", "governance/prompts", None),
    ("D-supplementary-artifact-templates/*", "governance/templates", None),
    ("F-human-gates-and-approvals/*", "governance/templates", None),
    ("H-enforcement-configs/governance-scripts/*.py", "governance/scripts", None),
    ("H-enforcement-configs/mcp-allowlist.yaml", "governance", None),
    # policy as code: checker configs sit at the repo root, where each tool looks for them
    ("H-enforcement-configs/policy-as-code/.gitleaks.toml", ".", None),
    ("H-enforcement-configs/policy-as-code/.spectral.yaml", ".", None),
    ("H-enforcement-configs/policy-as-code/.dependency-cruiser.cjs", ".", None),
    ("H-enforcement-configs/policy-as-code/policy/*", "policy", None),
    ("H-enforcement-configs/claude-code/CLAUDE.md", ".", None),
    ("00-governance/*", "governance", None),
    ("I-prompt-evaluation/eval-*", "governance/evals", None),
    # the constitution draft never lands on the live constitution; a person copies it
    ("J-agentic-harness/.specify/memory/constitution.md", "governance/packs/constitution", "constitution.draft.md"),
]
# (source folder, destination folder): copied with their sub-folders
TREES = [
    ("H-enforcement-configs/claude-code/.claude", ".claude"),
    ("H-enforcement-configs/copilot/.github", ".github"),
    ("H-enforcement-configs/github/.github", ".github"),
    ("J-agentic-harness/governance", "governance"),
    ("J-agentic-harness/.github", ".github"),
    ("J-agentic-harness/.github/skills", ".claude/skills"),
    ("K-standards-and-semantics/governance", "governance"),
]
FOLDERS = ["governance/baseline", "governance/approvals/project", "governance/decisions", "governance/packs",
           "governance/handoffs", "governance/stops", "governance/defects", "docs/adr", "docs/architecture"]
SEEDS = [  # (template in the library, starter file in the repo)
    ("F-human-gates-and-approvals/F12-decision-log.md", "governance/decisions/DECISIONS.md"),
    ("D-supplementary-artifact-templates/D08-assumptions-and-open-questions.md", "governance/open-items.md"),
    ("D-supplementary-artifact-templates/D01-baseline-manifest.md", "governance/packs/baseline/BASELINE-MANIFEST.draft.md"),
]
PREFIX_FILE = ("governance/trace-prefixes.txt",
               "# Extra requirement-ID prefixes for check_traceability.py, one per line.\n"
               "# FR, FS, NFR and AC are built in. The SRIH baseline also uses these two:\n"
               "SIM\nSYN\nBRU\n")
NEXT = """
Still to do by hand (in this order):
  1. python3 -m pip install pyyaml          # needed by governance/scripts/check_gate.py
  2. specify init --here --integration <copilot|claude>      (skip if .specify/ already exists)
  3. specify preset add --dev {lib}/C-speckit-preset-governed-sdd --priority 5
  4. specify extension add --dev {lib}/H-enforcement-configs/speckit-extension-govgates
  5. specify workflow add {lib}/H-enforcement-configs/speckit-workflow/governed-sdd.workflow.yml   (optional)
  6. Fill every <...> placeholder (AGENTS.md, CODEOWNERS, governance/harness/*, the constitution draft).
  7. Put the approved baseline documents in governance/baseline/ and list them in BASELINE-MANIFEST.md.
  8. Turn on the branch rules listed in {lib}/H-enforcement-configs/github/rulesets-checklist.md.
  9. Read governance/pack-alignment-review.md and settle the conflicts it lists.
 10. Owners confirm the Proposed values in governance/standards/, governance/semantics/,
     governance/regulatory/ and governance/agentic/.
 11. Security lead vets and approves each tool in governance/agentic/agent-inventory.yaml
     (component-vetting-policy.md) before the harness-quality workflow is made a required check.
 12. Work through governance/harness/rollout-checklist.md, then approve G0.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True, help="root of the product repo")
    ap.add_argument("--dry-run", action="store_true", help="show what would happen; change nothing")
    ap.add_argument("--force", action="store_true", help="overwrite files that already exist")
    a = ap.parse_args()
    target = os.path.abspath(a.target)
    if not os.path.isdir(target):
        sys.exit(f"Not a folder: {target}")
    if os.path.commonpath([target, LIB]) == LIB:
        sys.exit("Target is inside the library. Point --target at the product repo root.")
    done = {"copied": 0, "kept": 0, "folders": 0}

    def put(src, dst):
        if os.path.exists(dst) and not a.force:
            done["kept"] += 1
            print(f"  keep   {os.path.relpath(dst, target)} (exists)")
            return
        done["copied"] += 1
        print(f"  copy   {os.path.relpath(dst, target)}")
        if not a.dry_run:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)

    for pattern, dest, name in COPY:
        matches = sorted(glob.glob(os.path.join(LIB, pattern)))
        if not matches:
            sys.exit(f"Library file missing: {pattern}")
        for src in matches:
            if os.path.isfile(src):
                put(src, os.path.join(target, dest, name or os.path.basename(src)))
    for src_dir, dest in TREES:
        root = os.path.join(LIB, src_dir)
        if not os.path.isdir(root):
            sys.exit(f"Library folder missing: {src_dir}")
        for d, dirs, fs in os.walk(root):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in sorted(fs):
                if f.endswith(".pyc") or f == ".DS_Store":
                    continue
                src = os.path.join(d, f)
                put(src, os.path.join(target, dest, os.path.relpath(src, root)))
    for folder in FOLDERS:
        p = os.path.join(target, folder)
        if not os.path.isdir(p):
            done["folders"] += 1
            print(f"  mkdir  {folder}/")
            if not a.dry_run:
                os.makedirs(p)
                open(os.path.join(p, ".gitkeep"), "w").close()
    for src, dst in SEEDS:
        put(os.path.join(LIB, src), os.path.join(target, dst))
    pf = os.path.join(target, PREFIX_FILE[0])
    if not os.path.exists(pf):
        done["copied"] += 1
        print(f"  write  {PREFIX_FILE[0]}")
        if not a.dry_run:
            os.makedirs(os.path.dirname(pf), exist_ok=True)
            open(pf, "w").write(PREFIX_FILE[1])

    word = "Would copy" if a.dry_run else "Copied"
    print(f"\n{word} {done['copied']} files, kept {done['kept']} existing, created {done['folders']} folders.")
    print(NEXT.format(lib=LIB))
    return 0


if __name__ == "__main__":
    sys.exit(main())
