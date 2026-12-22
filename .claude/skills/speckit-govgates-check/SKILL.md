---
name: speckit-govgates-check
description: Check the gate needed before the next stage. Stop if it fails.
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: github-spec-kit
  source: govgates:commands/check.md
---

<!-- id: H-govgates-check | version: 2.1.0 | owner: tech-lead -->
## Rules
1. Work out the stage you are about to run and the gate it needs: specify→G1, plan→G2, tasks→G3, implement→G4, converge→G4.
2. Run `python3 governance/scripts/check_gate.py --gate <G#>` (it also checks earlier gates).
## Stop conditions
If it prints GATE CHECK FAILED: stop now, show the output, and use G01. Do not continue the stage.