<!-- id: G09 | version: 2.1.0 | owner: tech-lead | stage: all | status: draft -->
# G09 — Delegation And Subagent Results

## Purpose
Hand a bounded piece of work to a subagent without widening access, and check what comes back before using it.

## Inputs
Parent task and its trace IDs, the subagent role (a B role or the read-only reviewer), the approved files the subagent needs, the tools that role is allowed in A5.

## Steps
1. Delegate one bounded task. State the files it may read, the files it may write, the tools it may use, the evidence to return and when to stop.
2. Pass the smallest set of approved inputs that does the job. Never pass secrets, personal data or anything A5 keeps inside the repo.
3. A subagent never gets more access than the parent has. Do not use a subagent to do something the parent is blocked from doing.
4. A builder never delegates its own review. Reviews run under the reviewer role (E prompts), started by a person.
5. Treat the result as a claim, not a fact. Check each material finding against the approved sources and the files, and label it **verified**, **rejected** or **not checked**.
6. Record the delegation in the status block: role, task, inputs passed, result and what you verified.

## Stop conditions
The task needs wider access than the parent has; the subagent result conflicts with an approved source; a material claim cannot be checked. Stop and use G01.

## Output
A "Delegations" list in the A6 status block. If stopping, the G01 stop note plus `STATUS: stopped`.

## Human gate
Delegated work reaches people through the same gate as the parent task. Delegation never replaces an independent review or an approval.
