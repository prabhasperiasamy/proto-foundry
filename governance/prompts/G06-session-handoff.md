<!-- id: G06 | version: 2.0.0 | owner: tech-lead | stage: all | status: draft -->
# G06 — Session Handoff

## Purpose
Hand work to the next session or person.

## Inputs
Current session status, active feature folder, relevant artifacts.

## Steps
1. Write `governance/handoffs/<feature>-<date>.md`: stage, last task done, checks state, open items, next step.
2. Do not rely on chat memory; the handoff file is the record.

## Stop conditions
This prompt is itself a stop path. Wait for a human response before continuing.

## Output
The file named above plus the A6 status block with `STATUS: stopped`.

## Human gate
The named owner decides the next step.
