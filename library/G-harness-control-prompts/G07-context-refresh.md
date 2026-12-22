<!-- id: G07 | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->
# G07 — Context Refresh

## Purpose
Reload approved context at the start of a stage or session.

## Inputs
Current session status, active feature folder, relevant artifacts.

## Steps
1. Re-read constitution, manifest, active feature artifacts.
2. Run `check_gate.py` for the gate this stage needs.
3. State the versions and hashes you are working from.

## Stop conditions
Stop only if the gate check fails, a source is missing or newer than the manifest, or a hash does not match. Otherwise continue with the stage.

## Output
The versions and hashes you are working from, in the A6 status block. `STATUS: stopped` only if a stop condition above was met.

## Human gate
None unless a stop condition was met; then the named owner decides the next step.
