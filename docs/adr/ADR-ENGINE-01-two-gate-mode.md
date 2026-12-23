# ADR-ENGINE-01: a start gate, and a gate policy that governed repositories honour

- Status: proposed (owner decision pending; built test-first on 23 December 2026)
- Decider: the product owner
- Area: the SDD driver (`tools/sdd.py`, `tools/sdd_governed.py`), the sample backlog, the cloud's coordinator context

## Context

A feature runs through specify, plan, tasks, implement and converge, and stops at four gates: spec, plan,
tasks and pr. `features.yml` has a `gate_policy` per risk tier that names the gates a person decides; the
rest auto-approve when every check is clean. In a governed repository (one with the library's
`governance/scripts/check_gate.py`) the driver ignored that policy and made every gate a person's, because
the library requires a person at G2 to G5.

The owner asked for two human decisions per feature: one when the feature starts, one at the pull
request. "Clarify if it is one per feature or one per stage per feature? I wanted this to be human approved
when a feature starts through the SDD stages and one after the merge happens for the PR stage." The
delegation record (DLG-001) already lets fixed rules in code decide spec, plan and tasks for the owner,
which constitution Article 2.1 permits; the first product has run that way since 10 December 2026.

## Decision

1. **A start gate.** `start` joins the driver's gates, first in order. A tier that lists it in
   `gate_policy` makes the feature show as `awaiting start` before its first run, until a person runs
   `sdd approve <id> start --by <login>`. `sdd review <id>` shows the brief from `features.yml`. The gate
   is decided on the laptop and is not a workflow step: no agent stage and no cloud job runs for a feature
   nobody has approved, and nothing is wasted on a run that would stop at once. It cannot be rejected;
   the backlog entry is changed and then approved.
2. **The policy is honoured where the product says so.** `defaults.governed_gates` is `all` (the
   library's default, today's behaviour) or `policy`. With `policy`, the tier's list decides which gates a
   person takes; a clean gate (no blocking check, no blocking finding from the independent review) is
   approved in the name of the delegation record's delegate, and the library record (G2, G3, G4) is written
   in that name, so the next stage's gate check passes. With no valid delegation record the gate waits for a
   person: the rule never approves in nobody's name.
3. **Always a person's:** the constitution gate and the pr gate, whatever the tier says. `spec` leaves
   that set and is decided by the policy like plan and tasks; the sample backlog keeps it in every tier, so
   nothing changes for a product that does not edit its policy.
4. The cloud never decides the start gate (`agent_context.NOT_DELEGATED_GATES`), and `sdd-cloud run`
   already refuses a feature that is awaiting a gate.

A two-gate product sets, for every tier, `gate_policy: [start, pr]` and `governed_gates: policy`.

## Consequences

- For the first product this is a governance change as well as a setting: the library's gate model and the
  constitution expect a person at G2 to G4. The owner amends the constitution and narrows DLG-001 to what
  remains delegated (merge and push rights, the recorded approvals of the policy) before switching the
  setting. Until then the product keeps `governed_gates: all`.
- A gate approved by the policy is recorded with the delegate's login, bound to the file hashes, and
  logged in the audit trail as `gate_auto_approved` with `by`. `check_gate.py` accepts it through its
  existing `is_delegated_agent` rule; no change to the gate checker.
- The driver's own end-to-end tests predate this driver and are not evidence here (CHANGELOG 0.1.0). The
  behaviour is held by `tests/test_driver_gates.py`, which imports the driver against a temporary
  repository.

## Alternatives not taken

- A `gate-start` step in the workflows: every feature would spend a run (in the cloud, a job) only to stop
  at its first step. Deciding before the run gives the same approval without the round trip.
- Letting the policy approve in the name `auto-policy` in a governed repository: the library's gate checker
  refuses bot-like approvers that no delegation names, and Article 2.1 asks for a written delegation.
