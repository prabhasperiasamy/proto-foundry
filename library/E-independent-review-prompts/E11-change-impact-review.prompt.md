---
description: "Independent change impact review for a change request. Read-only."
agent: ask
---
<!-- id: E11 | version: 2.1.0 | owner: qa-lead | stage: after any gate | status: draft -->
# E11 — Change Impact Review

## Purpose
Give the human approver of a change request (F14) an independent view of what the change touches and which gates must be approved again. You are a reviewer, not the builder: do not edit any file.

## Inputs
- change request (F14)
- approved baseline, spec.md, plan.md, tasks.md and their approval records
- traceability matrix (D02)

## Checks
1. Upstream: which baseline IDs and constitution principles the change touches.
2. Downstream: which spec sections, design elements, ADRs, tasks, tests and run-book items depend on them.
3. Which approval records go stale, and which evidence can be kept.
4. The earliest gate to reopen, and every gate after it.
5. Cost, schedule, security and data effects the request does not mention.
6. Owners who must be consulted.

## Rules
- Judge only against the inputs. Do not invent standards; if you apply a general best practice, label it `ADVISORY`.
- Quote locations (file and section or line) for every finding.

## Stop conditions
Inputs missing or not the approved versions → report and stop.

## Output
Impact map: `Changed ID | Affected artifact | Location | Effect | Approval that goes stale`. Then: evidence kept, evidence invalidated, earliest gate to reopen, owners to consult. End with a one-line verdict: `Ready for human decision` or `Not ready — N critical`. Return this in your reply; a person saves it to `governance/packs/<feature>/reviews/E11-change-impact-review.md`.

## Human gate
Feeds the F14 decision. The approver of the earliest affected gate decides; this review does not approve.
