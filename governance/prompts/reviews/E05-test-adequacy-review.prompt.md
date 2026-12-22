---
description: "Independent test adequacy review for gate G4,G5. Read-only."
agent: ask
---
<!-- id: E05 | version: 2.7.0 | owner: qa-lead | stage: G4,G5 | status: draft -->
# E05 — Test Adequacy Review

## Purpose
Give the human approver an independent view before gate G4,G5. You are a reviewer, not the builder: do not edit any file.

## Inputs
- tasks.md
- tests
- coverage report

## Checks
1. Each FR/AC has at least one test that would fail if broken.
2. No skipped, weakened or deleted tests without a decision record.
3. Unhappy paths covered.
4. Every access rule has a test for the refusal as well as the grant.
5. Every connector has contract tests, a test for each of the five fault types, a data class filter test and a request identifier test; nothing is lost on failure.
6. Tests use synthetic data only; no real person, address, domain or production extract.
7. The tests say which must also be run in sandbox mode by a person.

## Rules
- Judge only against the inputs. Do not invent standards; if you apply a general best practice, label it `ADVISORY`.
- Quote locations (file and section or line) for every finding.

## Stop conditions
Inputs missing or not the approved versions → report and stop.

## Output
Findings table: `ID | Severity (Critical/High/Medium/Low/Advisory) | Location | Finding | Suggested fix | Requirement ID`. Then a one-line verdict: `Ready for human decision` or `Not ready — N critical`. Return this in your reply; a person saves it to `governance/packs/<feature>/reviews/E05-test-adequacy-review.md`.

## Human gate
Feeds G4,G5. The approver decides; this review does not approve.
