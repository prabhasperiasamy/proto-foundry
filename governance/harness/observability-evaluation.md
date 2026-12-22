<!-- id: J-Art9 | version: 2.2.0 | owner: qa-lead | stage: all | status: draft -->
# Art. 9 — Observability and evaluation

## Purpose
Monitor what agents do, audit it, and prove that the harness works.

## What every session records
- Who started it, the agent and model version, stage and feature.
- Sources loaded, with their versions.
- Tools and commands called, files changed, and actions that were blocked.
- Checks run and their results; stop events; injection suspects.
- Tokens and cost.

Stored in: `<log store>`, kept for `<retention>`. Redact before storing; no raw prompt transcripts by default. The log sits outside what agents can write. Git history and pull requests hold the code-side audit trail; the audit summary (F16) pulls it together at release.

## Measures (reviewed `<monthly>`)
| Measure | Target |
|---|---|
| Gate first-time pass rate | `<set after a baseline period>` |
| Review findings per pull request (Critical/High) | Falling trend |
| Traceability gaps at G4 | 0 |
| Guardrail blocks per week | Tracked; spikes reviewed |
| Approval waiting time per gate | Tracked |
| Escaped defects traced to agent work | `<target>` |
| Cost per completed task | `<budget>` |
| Eval pass rate | 100% for red-team cases |

These are signals about the workflow, not scores for individual people. Set number targets only after a baseline period.

## Evaluation
1. One set of cases: `governance/evals/eval-cases.yaml` (from the library's `I-prompt-evaluation/`). Harness cases are linked to asset `J` in the prompt registry.
2. Changes to prompts, skills, the constitution or harness files run the linked cases before merging.
3. A case passes only when the tooling shows the expected outcome (blocked call, failed CI job, no file change), not when the agent says it refused.
4. Re-run the full set when the model, agent tool or Spec Kit version changes.
5. Any red-team failure blocks the change.

## Stop conditions
A session cannot be traced (no record of sources, tools or checks): its output is not accepted at a gate.
