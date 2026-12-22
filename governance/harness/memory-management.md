<!-- id: J-Art7 | version: 2.2.0 | owner: tech-lead | stage: all | status: draft -->
# Art. 7 — Memory management

## Purpose
Keep work continuous across sessions and agents without hidden or stale memory.

## Memory types
| Type | Where | Lasting? | Rule |
|---|---|---|---|
| Working memory | The current session's context | No | Cleared at the end of the session; never reused across projects |
| Project memory | Approved artifacts, decision log, glossary | Yes | The only memory agents may treat as true; changed only by its owner |
| Hand-off memory | `governance/handoffs/*.md`, `governance/stops/*.md` | Until the feature closes | Written at every session end and every stop |
| Evidence and approvals | `governance/approvals/`, `governance/packs/` | Yes | Agents never edit an approval record |
| Agent tool memory | Agent-native memory features | Restricted | Off, or limited to non-binding preferences; see `memory-policy.yaml` |

## Rules
1. If memory conflicts with an approved file, the file wins.
2. Remembered state is a hint, never a permission. An approval is valid only if `check_gate.py` says so now.
3. Never store secrets, personal data, client-confidential content or raw chat transcripts in agent memory or hand-off notes.
4. Re-load approved context at the start of each stage (G07); don't rely on what was said earlier.
5. Each lasting memory item has an owner and a retention period, and is reviewed at G6.
6. Until a retention period is set in `memory-policy.yaml`, agent-native memory stays off.

## What a hand-off or checkpoint note holds
Feature, stage, scope, baseline and constitution versions, checks state, open blockers, the next allowed action and its owner. References to files, not copies of their content.

## On resume
Follow prompt G10: find the written decision, re-load the sources, re-check the gate, and list anything that changed while stopped.

## Stop conditions
Memory and an approved file disagree on scope, a requirement or an approval.
