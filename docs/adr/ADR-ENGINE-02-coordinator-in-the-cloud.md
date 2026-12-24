# ADR-ENGINE-02: the coordinator's scheduled duties run in the cloud

- Status: accepted (owner, 24 December 2026: "approve ADR-ENGINE-02, plan it as an engine feature"); planned as
  `docs/features/ENG-01-coordinator-pass/` (spec, plan, tasks); nothing built yet
- Decider: the product owner
- Area: the cloud module (`sdd_cloud/coordinate.py`, `dispatch.py`, Terraform), the library's gate watch rules
- Proposal: `docs/proposals/coordinator-in-the-cloud.md`

## Context

The engine already runs a coordinator job in the cloud for gate decisions under a delegation record. The
duties around those decisions (the heartbeat over every open feature, pulling finished stages, the merge
step, the gate suite and the pictures check at the pr gate, the reports that tell the owner what waits) are
run by a Claude Code session on the owner's laptop. In the first product that session missed a gate for 5
hours when its alarm was not re-armed, and for 13 hours when a question blocked its heartbeat
(`docs/lessons.md`, lesson 2). A scheduled duty inside a conversational session has no guarantee of running.

## Decision (proposed)

1. `sdd-coordinate` gains a `pass` mode started by Cloud Scheduler every 15 minutes. A pass reads the
   driver state in the bucket, lists every feature awaiting a gate or failed, runs the merge step and starts
   the gate suite for features at their pr gate, writes a `pending` report and a decision log entry, and
   publishes an incident event for any gate waiting longer than 30 minutes, every pass until it is decided.
2. The start and pr gates stay a person's, decided from the report on the laptop with the two commands
   that exist today. The delegation record keeps naming what the cloud may approve. `land` stays a
   person's command.
3. The gate watch rules leave the AGENTS file for the job's code and tests. The laptop session becomes
   optional.

## Consequences

- A gate can no longer wait unseen because a laptop slept or a session stopped; the incident is in the
  bucket within 15 minutes of the deadline and `sdd-cloud status` shows it.
- The product owner's part of a feature is two decisions and the commands that record them.
- The job image carries the browser dependencies for the pictures check; about 96 light job starts a day.
- Costs a feature's worth of engine work: a `pass` mode, a Scheduler resource, a report format, tests,
  a runbook section. Planned as an engine feature with its own spec if approved.

## Alternatives not taken

- **A laptop daemon** (launchd) instead of a cloud job: same single point of failure as the session,
  on a machine that sleeps.
- **Push notifications to the owner** instead of a report: declined earlier (owner decision Q6).
- **Moving the start and pr gates into the cloud as well**: against the two-gate mode's reason to exist
  (ADR-ENGINE-01): those two decisions are the owner's.
