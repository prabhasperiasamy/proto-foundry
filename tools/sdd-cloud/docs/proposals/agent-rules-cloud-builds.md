# Proposal: allow rules for cloud build stages

**Applied.** The product owner applied this patch on the base branch on 10 Dec 2026 as `d2b397ed8e`, and pushed it. Observed: the committed settings match the patched copy exactly. The optional step that makes the scripts executable was not taken; they are still mode `100644`.

The coordinator reported on 10 Dec 2026 (about 21:45) that cloud build stages refuse shell commands. `.claude/settings.json` is human-owned, so the fix is a patch for the product owner to apply: [agent-rules-cloud-builds.patch](agent-rules-cloud-builds.patch).

## 1. What happened (Observed by the coordinator, from `sdd-cloud logs`)

- **F-033** (run `F-033-20261210T102653-8cde`): the implement stage built nothing (0 of 107 tasks).
  - "This command requires approval" refused these:
    - `bash .specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks`. The direct run before it gave "Permission denied".
    - `uv run governance/scripts/check_gate.py`.
    - "the build, test, lint, typecheck and scan commands" (exact text not given).
  - The fix stage then ran no tests ("command needs approval"), and converge stopped.
- **F-020** (run `F-020-20261210T030019-2701`): its latest fix stage also had commands refused.

## 2. Cause

**Not the 17:54 image (Observed).**
- Since the 12:42 image, the step job's code has not changed: only the coordinator job did (T052).
- Claude Code is pinned to 2.1.334 with a checksum.
- `.claude/settings.json`, `.claude/hooks/` and `agent.env` have not changed since 8 Dec.

**Where a cloud agent's command rules come from (Observed in the files):**
- `agent.env`, `SPECKIT_INTEGRATION_CLAUDE_EXTRA_ARGS`: `--allowedTools`, for the stage's own agent.
- `.claude/settings.json`: `permissions.allow`, for the stage's agent and, as far as is known, a subagent (finding 9).
- Nothing else. A laptop's git-ignored `.claude/settings.local.json` does not travel, and the job adds no rule while `laptop_only` is empty.

**The stage instructions lead to commands neither source allows.** Observed in the files, and checked with the imitation matcher in the tests:

| Command | Where the agent gets it | Settings | agent.env |
|---|---|---|---|
| `.specify/scripts/bash/check-prerequisites.sh --json ...` | implement skill, step 1 | no | yes, but the script is not executable, so it fails |
| `bash .specify/scripts/bash/check-prerequisites.sh ...` | the agent's retry after "Permission denied" | no | no |
| `python3 governance/scripts/check_gate.py ...` | govgates-check skill, implementer agent | yes | yes |
| `uv run governance/scripts/check_gate.py ...` | the implement skill names a bare `check_gate.py`; the agent chose uv | no | no |
| `npx vitest run --changed <base branch>` | `prompts/fix-failures.md`, `prompts/apply-feedback.md` | no | no |
| `npx playwright test ...` | "the browser specs" in the same prompts | no | no |
| `npm ci` | packages | no | yes |
| `npm test`, `npm run build`, `npm run lint` | checks | yes | yes |
| `npm run type-check` | checks (the script's real name) | no: the settings say `npm run typecheck *` | yes |

- `.specify/scripts/bash/*.sh` have been mode `100644` since `18946329a` (1 Dec, "Switch the build agent to Claude Code"). The laptop's copies are not executable either.
- **Why earlier cloud builds got further (Inferred):** the same rules applied to them. An agent that switches to `python3` or `npm test` carries on; F-033's agent stopped instead.
- **The build and test refusals (Inferred):** `npm run build`, `npm test` and `npm run lint` match `agent.env`'s rules. If those exact commands were refused, they most likely ran in a subagent, which may not get the command-line rules (finding 9). The patch covers that case too.

## 3. The change (the patch)

Twelve rules are added to `permissions.allow` in `.claude/settings.json`. Nothing is removed, and `deny`, `ask` and `defaultMode` are unchanged.

| Added | Why |
|---|---|
| `Bash(.specify/scripts/bash/*)`, `Bash(python3 governance/scripts/*)`, `Bash(npm ci*)`, `Bash(npm run *)`, `Bash(npm test*)`, `Bash(git rev-parse*)`, `Bash(git branch --show-current*)`, `Bash(shasum *)` | `agent.env`'s eight patterns, so a subagent gets the same rules as the stage's agent (finding 9) |
| `Bash(bash .specify/scripts/bash/*)` | the retry after a non-executable script |
| `Bash(uv run governance/scripts/*)` | the gate check as agents in this repository tend to write it |
| `Bash(npx vitest *)`, `Bash(npx playwright test *)` | what the fix and apply-feedback prompts tell the agent to run |

**For the owner to weigh:**
- `.claude/settings.json` also applies to interactive Claude Code sessions in this repository. These commands will stop asking there too.
- `npm run *` allows every npm script, for example `start:background`. The stage's own agent already has it through `agent.env`.
- `uv run` may set up a Python environment the first time it runs, which can download packages.
- `npx vitest` and `npx playwright test` run the installed packages. A headless `npx` cannot install a missing package without a yes (Inferred). Any other `npx` command, `npm install`, `uv add` and `git push` still ask (tested).

**Optional, not in the patch:** make the five `.specify/scripts/bash/*.sh` executable again, so the direct form the skill names works. A later Spec Kit upgrade may reset this.

**Separate, not fixed here:** F-033's `verify.log` ends part-way through vitest, with no summary. Finding the cause needs the end of that log and `.sdd-verify/verify.exit`. A value of 124 or 137 would point to the step's 3600 s limit or memory.

## 4. After applying

- The change reaches a feature only when it is next sent from the laptop, because a feature in the cloud keeps the base branch it was sent with.
- F-033 (held at convergence, 0 of 107 done) needs its build sent again, and F-035 needs `sdd-cloud release`. Both are the coordinator's calls once the change is on the base.

## 5. To apply (a person, from the main checkout on the base branch)

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/agent-rules-cloud-builds.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/agent-rules-cloud-builds.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih diff -- .claude/settings.json
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(agents): allow rules for cloud build stages, the same for subagents (product owner)" -- .claude/settings.json
```

Optional, to make the scripts executable:

```bash
chmod +x /Users/karansai/code/stakeholder-management-rih/.specify/scripts/bash/*.sh
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(speckit): bash scripts executable again (product owner)" -- .specify/scripts/bash
```

Then push the base:

```bash
git -C /Users/karansai/code/stakeholder-management-rih push origin chore/sdd-factory-setup
```

To undo before committing, reverse-apply the same patch with `git apply -R`; after committing, revert the commit.

## Tests

`tools/sdd-cloud/tests/test_agent_rules_proposal.py` (15 tests) checks that:
- the patch applies to this branch, or is already applied;
- every existing rule stays, and `deny` and `ask` are unchanged;
- each command in the table is allowed once the patch is applied;
- every `agent.env` `--allowedTools` pattern is also a settings rule;
- `git push`, `npm install`, other `npx` commands and `uv add` are still not allowed.

The matcher imitates Claude Code's `Bash(...)` rules; it is not Claude Code itself. The real check is the next cloud build.

## Sources used

| Path | Version |
|---|---|
| `.claude/settings.json`, `agent.env` | base `0aaa0d233a` (unchanged since 8 Dec) |
| `.claude/skills/speckit-implement/SKILL.md`, `.claude/skills/speckit-govgates-check/SKILL.md`, `.claude/agents/implementer.md` | base `0aaa0d233a` |
| `prompts/fix-failures.md`, `prompts/apply-feedback.md`, `workflows/sdd-feature-governed.yml` | base `0aaa0d233a` |
| `tools/sdd-cloud/job/entrypoint.py`, `image/Dockerfile` | `chore/sdd-cloud` `7c20a517f`; compared with `a7c5784d` |
| `docs/phase2-evidence.md` finding 9, `implementation-notes.md` finding 4 | `chore/sdd-cloud` |
