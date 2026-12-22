---
name: speckit-govgates-trace
description: Run traceability for the active feature and report gaps.
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: github-spec-kit
  source: govgates:commands/trace.md
---

<!-- id: H-govgates-trace | version: 2.0.0 | owner: qa-lead -->
## Rules
Run `python3 governance/scripts/check_traceability.py --feature <NNN> --stage <tasks|implement|converge> --report specs/<NNN-name>/traceability.md`.
Report gaps. Do not edit spec.md or plan.md to close them; list them for the human.

## Stop conditions
Script missing or feature folder not found: report and stop.