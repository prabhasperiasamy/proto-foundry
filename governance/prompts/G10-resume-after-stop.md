<!-- id: G10 | version: 2.1.0 | owner: tech-lead | stage: all | status: draft -->
# G10 — Resume After Stop

## Purpose
Restart work safely after a stop note, a rejected gate, an incident or a paused session.

## Inputs
The stop note (`governance/stops/`) or handoff file (`governance/handoffs/`), the person's written decision, the active feature folder.

## Steps
1. Find the written human decision that allows the restart (decision log entry, approved change request or reply on the stop note). No written decision, no restart.
2. Run G07 context refresh: reload the constitution, manifest and feature artifacts, and run `check_gate.py` for the gate this stage needs.
3. Compare the current files with the last safe state named in the stop note. List anything that changed while stopped and who changed it.
4. Restate the remaining scope. If the decision changed scope, design or an approved artifact, the change request (F14) and re-approval come first.
5. Never retry the action that was blocked or denied unless the decision names it.
6. Continue from the first unfinished task and say so in the status block.

## Stop conditions
No written decision; approval missing or stale; files changed while stopped and nobody owns the change; the decision is wider than the approver's gate. Stop and use G01.

## Output
A "Resumed from" line in the A6 status block: stop note, decision reference, gate checked, first task resumed.

## Human gate
The owner named in the stop note decides the restart. The agent never clears its own stop.
