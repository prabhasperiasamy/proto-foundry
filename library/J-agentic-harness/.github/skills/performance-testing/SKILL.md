---
name: performance-testing
description: "Set performance budgets for a plan, or write and run a load test, frontend budget check or capacity check. Use it whenever a task mentions performance, load, speed, slow pages, latency, page weight, concurrency, capacity or request limits, and when convergence needs performance evidence."
license: Proprietary
---
<!-- id: J-skill-performance-testing | version: 2.5.0 | owner: qa-lead | stage: plan,implement,converge | status: draft -->
# Performance testing

## Why this matters
Targets are only met if they are tested with realistic data and with security switched on, because access checks are part of the cost. A threshold changed to pass proves nothing.

## When to use
- A plan states which performance budgets a feature touches.
- A task adds a load test or a budget check.
- Convergence needs performance evidence.

## Inputs
- Non-Functional Specification section 3 (targets and capacity figures)
- `governance/standards/quality-performance-observability-standard.md` (QP-12 to QP-19)
- Template `governance/templates/D05-nfr-verification-plan.md`
- The synthetic data pack at year-3 volumes

## Procedure
1. List the targets the feature touches by ID. Do not invent a target; a missing one is a question for the product owner.
2. Describe the load: users, mix of actions, data volume, duration (NFR-PERF-01, NFR-PERF-09).
3. Seed synthetic data at year-3 volumes with security applied, so access checks are part of the measurement.
4. Write the test with thresholds taken from the target IDs, so the run fails when a target is missed.
5. For frontend routes, add the lab budget check (FE-32, FE-33).
6. Check platform request usage against the limit and the 50% headroom rule (NFR-PERF-10).
7. Run against the simulation environment only. Record the environment, data pack version and results.
8. Report each target as met or missed with the measured value. Never adjust a threshold to pass.

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Never run a load test against a client or production environment.
- Results are Observed only if the run happened in this session.

## Output
- Test scripts, thresholds and a results table for the D05 plan and the gate pack.

## Stop conditions
- A target cannot be met by the approved design, or the test needs real data.

## Examples
- Good: "NFR-PERF-03: 95th percentile search 3.8 s at 200 users, year-3 pack v1.0 — met."
- Bad: Raising a threshold from 3 s to 5 s because the run failed.
