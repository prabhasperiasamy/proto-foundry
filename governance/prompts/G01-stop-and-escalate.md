<!-- id: G01 | version: 2.1.0 | owner: tech-lead | stage: all | status: draft -->
# G01 — Stop And Escalate

## Purpose
Stop safely and hand the decision to a person.

## Inputs
Current session status, active feature folder, relevant artifacts.

## Steps
1. Stop all edits. Do not try a workaround.
2. Write `governance/stops/<date>-<feature>-<short>.md`: what you were doing, what blocked you, options with consequences, who should decide.
3. Leave the branch in a clean, building state or say clearly that it isn't.
4. Name the last safe state (commit) so work can restart from it under G10.

## Stop conditions
This prompt is itself a stop path. Wait for a human response before continuing.

## Output
The file named above plus the A6 status block with `STATUS: stopped`.

## Human gate
The named owner decides the next step.
