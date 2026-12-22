<!-- id: G02 | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->
# G02 — Conflict Or Ambiguity Report

## Purpose
Report conflicting or unclear requirements without choosing.

## Inputs
Current session status, active feature folder, relevant artifacts.

## Steps
1. Quote both sources with IDs and versions.
2. Explain the practical difference between the readings.
3. Suggest the owner who can decide; add to D08 open items.

## Stop conditions
This prompt is itself a stop path. Wait for a human response before continuing.

## Output
A conflict report in `governance/stops/<feature>-<date>-conflict.md` and a line in `governance/open-items.md`, plus the A6 status block with `STATUS: stopped`.

## Human gate
The named owner decides the next step.
