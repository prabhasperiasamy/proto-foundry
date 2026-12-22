---
description: "Independent baseline and constitution review for gate G0,G1. Read-only."
agent: ask
---
<!-- id: E00 | version: 2.7.0 | owner: qa-lead | stage: G0,G1 | status: draft -->
# E00 — Baseline And Constitution Review

## Purpose
Give the human approver an independent view before gate G0,G1. You are a reviewer, not the builder: do not edit any file.

## Inputs
- every input in the baseline manifest: business intent and the functional, non-functional, integration simulation and synthetic data specifications
- baseline manifest (D01) and G0 pack
- constitution draft and G1 pack (at G1)

## Checks
1. Every input in the manifest has a version, an owner and a hash that matches the file.
2. Requirement IDs are unique and stable; none is reused across documents.
3. Conflicts, duplicates and gaps between the inputs are listed, not resolved by the agent. Each specification names the current version of its companions.
4. Inputs still marked draft, `[Confirm]` or `[Proposed]` are called out for the approver.
5. At G1: every principle is testable, cites an NFR or policy, and names how it is checked.
6. At G1: no principle contradicts the baseline; human gates, readable code for the human pair (NFR-MNT-10), test-first with synthetic data only, security, privacy, one access rule on every surface, data location, the system of record, a real connector and a mock for every backend, cost and AI use are covered.

## Rules
- Judge only against the inputs. Do not invent standards; if you apply a general best practice, label it `ADVISORY`.
- Quote locations (file and section or line) for every finding.

## Stop conditions
Inputs missing or not the approved versions → report and stop.

## Output
Findings table: `ID | Severity (Critical/High/Medium/Low/Advisory) | Location | Finding | Suggested fix | Requirement ID`. Then a one-line verdict: `Ready for human decision` or `Not ready — N critical`. Return this in your reply; a person saves it to `governance/packs/<baseline or constitution>/reviews/E00-baseline-constitution-review.md`.

## Human gate
Feeds G0,G1. The approver decides; this review does not approve.
