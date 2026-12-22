<!-- id: G05 | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->
# G05 — Rollback

## Purpose
Undo agent changes safely.

## Inputs
Current session status, active feature folder, relevant artifacts.

## Steps
1. List the commits from this session.
2. Propose `git revert` of those commits in a new branch; do not rewrite history or force-push.
3. Re-run tests and report.

## Stop conditions
This prompt is itself a stop path. Wait for a human response before continuing.

## Output
A rollback proposal in `governance/stops/<feature>-<date>-rollback.md` naming the commits and the new branch, plus the A6 status block with `STATUS: stopped`.

## Human gate
The named owner decides the next step.
