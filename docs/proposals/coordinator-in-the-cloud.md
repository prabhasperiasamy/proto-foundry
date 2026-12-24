# Proposal: the coordinator runs in the cloud

**Status:** accepted by the owner, 24 December 2026 (ADR-ENGINE-02). Planned as engine feature ENG-01,
`docs/features/ENG-01-coordinator-pass/`. Nothing here is built.

## What the coordinator is today

Two things share the name:

1. **The cloud's `sdd-coordinate` job** (`sdd_cloud/coordinate.py`, `delegated.py`, `waves.py`): when a
   stage stops at a gate, it rebuilds the gate, drafts the decision with the read-only coordinator prompt
   and, in delegated mode under the delegation record, approves spec, plan, tasks, convergence and (under
   wave approvals) pr, then queues the next stage. It exists, is tested and runs in the first product.
2. **The laptop coordinator**: a Claude Code session on the owner's laptop that watches every non-closed
   feature on a heartbeat, runs `sdd-cloud run --ready`, pulls finished stages, runs the merge step, the
   gate suite and the pictures check at the pr gate, drafts owner records, writes progress notes and tells
   the owner what to decide. It holds the engine's "gate watch" rules in its AGENTS file.

The second is where the first product's incidents happened (`docs/lessons.md`, lesson 2): a one-shot alarm
not re-armed (5 hours), a blocking question that froze the heartbeat (13 hours), a laptop asleep. None of
these is a fault of the rules; they are faults of running a scheduled duty inside a conversational session
on a laptop.

## The proposal

Move the laptop coordinator's **scheduled duties** into the foundry, as a third kind of job run on a
schedule next to the dispatcher, and leave the **decisions** where they are: the start gate and the pr
gate are a person's, on the laptop or wherever the person is.

| Duty today (laptop session) | In the cloud | Already there |
|---|---|---|
| Heartbeat over every non-closed feature | A Cloud Scheduler trigger every 15 minutes starts `sdd-coordinate` in `pass` mode: it reads the driver state in the bucket, lists every feature awaiting a gate or failed, and acts or reports | the dispatcher's own schedule, `coordinate` runs per gate |
| `run --ready` | The dispatcher's starter already queues ready features from the state in the bucket (`auto_start`) | yes (phase 6, FR-56) |
| Draft and record gate decisions | `sdd-coordinate` in delegated mode | yes |
| Pull at the pr gate, merge step, gate suite, pictures check | The job does the merge step and starts the gate suite from the bucket's base and the feature's branch; the pictures check compares against the cloud's own pictures; the result is a pr-gate report in the bucket that `sdd-cloud status` and `pull` show | gate suite yes; merge step and pictures laptop-only |
| Tell the owner what waits | A `pending` report in the bucket, refreshed each pass; `sdd-cloud status` prints it; no push notification (owner decision Q6) | status, watch |
| Decide start and pr | Stays a person's: `sdd approve <id> start` and `sdd-cloud decide <id> approve pr` on the laptop, from the report | yes |
| Progress notes, owner records | The pass writes the decision log entries the laptop session wrote by hand (`.sdd/coordinator/overnight-decisions.md`) | partly (delegated approvals) |

A laptop is then needed for two commands per feature and for anything the constitution reserves to a person.
The engine's gate watch rules move from an AGENTS file into code with a test: a pass that finds a gate
waiting longer than 30 minutes writes an incident event, every pass, until a person sees it.

## What it costs

- One scheduled job start every 15 minutes at the light size (about 96 starts a day; each a few seconds
  when nothing waits). Within the vCPU budget the dispatcher already reserves.
- The merge step and pictures check in the cloud need the job image to carry the product's browser
  dependencies for the pictures check; the gate suite image already does.
- A `pass` mode in `coordinate.py`, a Scheduler resource in Terraform, a report format, and the tests.
  Order of size: the phase 6 intake work.

## What it does not change

- No gate a person owns moves to the cloud. The delegation record still names what the cloud may approve.
- No push from the cloud to the base branch: `land` stays a person's command, as today.
- The laptop session can still run; it becomes optional, and its rules become the job's tests.

## Decision asked of the owner

Approve the direction (ADR-ENGINE-02) so the next engine version can plan it as a feature with its own
spec, or keep the coordinator on the laptop and accept the heartbeat's dependence on a running session.
