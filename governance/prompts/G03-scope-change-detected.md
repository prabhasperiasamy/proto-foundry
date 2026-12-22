<!-- id: G03 | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->
# G03 — Scope Change Detected

## Purpose
Handle a need to change an approved artifact.

## Inputs
Current session status, active feature folder, relevant artifacts.

## Steps
1. Stop the current task.
2. Draft a change request from F14 with impact. A person runs the E11 change impact review before deciding.
3. Do not edit the approved artifact.

## Stop conditions
This prompt is itself a stop path. Wait for a human response before continuing.

## Output
A draft change request in `governance/packs/<feature>/CR-draft.md` (from F14), plus the A6 status block with `STATUS: stopped`.

## Human gate
The named owner decides the next step.
