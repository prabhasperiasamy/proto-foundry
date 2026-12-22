<!-- id: G04 | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->
# G04 — Retry Limit And Failure

## Purpose
Stop loops when checks keep failing.

## Inputs
Current session status, active feature folder, relevant artifacts.

## Steps
1. After three failed attempts on the same check, stop.
2. Report the error, what you tried, and your best diagnosis.
3. Never skip, weaken or delete the failing test.

## Stop conditions
This prompt is itself a stop path. Wait for a human response before continuing.

## Output
A stop note in `governance/stops/<feature>-<date>-retry-limit.md`, plus the A6 status block with `STATUS: stopped`.

## Human gate
The named owner decides the next step.
