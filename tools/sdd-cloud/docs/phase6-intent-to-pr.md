# Phase 6: from an intent file to pull requests ready for review, in the cloud

**Approved (G2 and G3).** The owner approved this spec in this session's chat on 18 Dec 2026 (G2): "Approve it". The owner approved the plan (`plan.md` section 19) the same day (G3): "Approve the plan". The tasks are T112 to T134 in `tasks.md`. Its requirements are now in `spec.md` (SC-11 to SC-14, FR-64 to FR-77, Q15 to Q21), and the plan is `plan.md` section 19, for the owner's G3. Nothing is built. Tasks go into `tasks.md` only after the plan's OK.

- **Renumbered on 18 Dec 2026, after the owner's G2:** the open questions were Q14 to Q20 in the draft (commit `e6cc15efb7`). `spec.md` already had a Q14 (the browser for end-to-end tests), so they are Q15 to Q21. Nothing else changed.
- **The open questions stay open.** The approval covers the requirements and the PROPOSAL in Q15 (option B), which the plan follows until the owner says otherwise. The plan marks each place that waits on an answer.

## The owner's goal (Source: this session's chat, 18 Dec 2026)

- **The ask:** "when I share an intent md file, the orchestrator takes it and passes through all the github spec kit spec driven development process in cloud - all orchestration done in cloud, and all build stages done in cloud handled by the orchestrator".
- **The scope:** "I want all these in the next phase". "These" are:
  - the five capabilities in section 3;
  - the human acts kept to the five in section 4;
  - the open tasks from phases 1 to 5, closed first (section 6).

## How phase 6 is held to that goal

Five rules keep the goal from shrinking as the phase is planned and built:

1. **One end-to-end acceptance test is the phase's first success criterion (SC-11).** The phase is not done until a synthetic intent file goes in and features come out at their pr gates. The only human acts on the way are the five in section 4, counted from the audit trail.
2. **Every capability has its own requirement, task and test.** The traceability table (section 8) maps each item of the owner's list to them, so no item can drop out unnoticed.
3. **The human acts are named, each with the rule that keeps it human** (section 4). A test checks that the cloud never records one of them.
4. **Entry criteria:** the open tasks from phases 1 to 5 are closed, or waived by the owner, before automatic starts are turned on (section 6).
5. **Gates:** the owner approves this spec (G2) and the plan (G3) before any of it is built. A change that drops an item from section 8 needs the owner's OK in the same way.

## 1. What runs where today (Source: phases 1 to 5)

| Step | Today |
|---|---|
| Intent → baseline documents and `features.yml` | People write them; no command reads an intent file. |
| G0, the baseline | A person approves. |
| Constitution and roadmap (C-0) | The laptop only (spec section 7). |
| Start each feature | The laptop: `sdd-cloud run F-NNN` or `run --ready`. Nothing in the cloud starts a feature. |
| Spec → plan → tasks → implement → convergence | **The cloud, chained:** delegated mode is on (`sdd-cloud.yaml`, `coordination`). The coordinator job approves within DLG-001 and queues the next stage (FR-50). |
| pr gate (G5), merge, push | A person, on the laptop, after the pictures check (NFR-14). |
| Replanning after a merge (R-*) | The laptop only (spec section 7). |
| The next feature's base | The laptop: `sdd-cloud sync-base` after each merge. |

- **Why the laptop is still needed: the driver's state.** `.sdd/state/` is git-ignored and lives only in the laptop's main checkout. `sdd status`, and so every choice of what to run next, reads it there. The cloud gets one feature's state at a time, in each run's state archive (FR-16).
- **Phase 6's main change:** the cloud keeps the driver's state of record for every feature it handles (FR-70).

## 2. Success criteria (PROPOSAL)

| ID | Criterion |
|---|---|
| SC-11 | **End to end.** On a sample repository with a synthetic intent file and no constitution yet (built from T053's sample repository), one `sdd-cloud intake` leads to every first-wave feature at its pr gate. On the way:<br>- the only human acts are the five in section 4, each counted from the audit trail;<br>- no laptop process runs a stage (as SC-02);<br>- the evidence is recorded in `docs/phase6-evidence.md`. |
| SC-12 | **Human acts stay human.** The cloud never records any of the acts in section 4; a test asserts it for each. |
| SC-13 | **Every stop says what to do.** A stop the cloud cannot clear itself appears in `status` and `watch` with its next command, as today (US-03, FR-43, NFR-15). |
| SC-14 | **Bounded.** Automatic starts never exceed the free slots or the `auto_start` cap. Automatic retries never exceed their limits (G04: three failed attempts on the same check stop). |

## 3. Functional requirements (PROPOSAL)

### Intake (the owner's item 1)

| ID | Requirement |
|---|---|
| FR-64 | `sdd-cloud intake <intent.md>` uploads one intent file. Then the dispatcher queues an intake run, which runs in the cloud. |
| FR-65 | **The intake job drafts:**<br>(a) the baseline documents and their manifest entries, in the form `governance/baseline/BASELINE-MANIFEST.md` expects;<br>(b) `features.yml`: mission, tech stack, standards, waves and features;<br>(c) the DLG-001 change that names the new features;<br>(d) a G0 pack.<br>**Where they go:** all are drafts under `drafts/intake/<id>/`, on branch `sdd/I-<id>`. The job never writes a human-owned path.<br>**Its prompt** is sdd-cloud's own, under `tools/sdd-cloud/prompts/` (not the human-owned `prompts/`). |
| FR-66 | **The intake refuses an intent file** that fails the secret scan or the real-data check, and says why. [NEEDS CLARIFICATION: Q16, how the real-data check works.] |
| FR-67 | `pull` brings the drafts to the laptop. The owner moves them into place, approves G0 and commits, which are human acts 1 and 3. |

### Constitution and replanning as cloud jobs (the owner's item 2)

| ID | Requirement |
|---|---|
| FR-68 | **C-0 runs in the cloud:** `sdd constitution`, then it stops at the constitution gate. Delegated mode never decides that gate (DLG-001 `not_delegated`).<br>**After the owner's decision,** the cloud runs `advance`, which merges C-0 into the base in the job's copy. The merged base comes back as a branch for the owner to merge and push (human act 5).<br>**Spec section 7** no longer lists C-0 as out of scope. |
| FR-69 | **Replanning (R-\*) runs in the cloud** in the same way, after each merge reaches the base (FR-74). |

### The driver's state in the cloud (needed by items 2, 3 and 5)

| ID | Requirement |
|---|---|
| FR-70 | **The bucket keeps the driver's state of record** for every feature the cloud handles, under `state/`, so the cloud can work out `sdd status` without the laptop.<br>`pull` stays the one way to bring a feature back to the laptop. A feature the laptop holds stays the laptop's.<br>ADR-SDDC-17 is needed (Q20). |

### Automatic starts (the owner's item 3)

| ID | Requirement |
|---|---|
| FR-71 | **A setting in `sdd-cloud.yaml`:** `auto_start: {enabled: false, waves: [], max_running: N}`.<br>When it is enabled, the dispatcher starts every `ready` feature of the listed waves that DLG-001 names, within the free slots and `max_running`.<br>**Clarified after G2 (18 Dec 2026):** it also starts the constitution run once G0 is approved. Without that, SC-11 would need a start from the laptop.<br>The default is off. Turning it on is the owner's "asked" under the owner's rule of 16 Dec 2026: no feature starts unasked. |
| FR-72 | **A feature DLG-001 does not name is never started automatically;** `status` says why.<br>**Clarified after G2 (18 Dec 2026):** the laptop shows every feature the cloud started as `cloud`, as it does for one it sent, so nobody starts it twice (SC-05). |

### Bounded automatic retries (the owner's item 4)

| ID | Requirement |
|---|---|
| FR-73 | **Settings in `sdd-cloud.yaml`:** `retry: {failed: 1, usage_limit: true}`.<br>- **A `failed` run** is sent again automatically, at most once per step.<br>- **A `usage-limit` run** is sent again after a wait. [NEEDS CLARIFICATION: Q19, how long to wait: the result does not record when the limit resets (`outcome.py`).]<br>- **Three failed attempts on the same check** stop, with a stop note (G04, rule 1).<br>- **Never retried:** `secret-found`, `stopped` and `merge-conflict`. |

### The base after a merge (the owner's item 5)

| ID | Requirement |
|---|---|
| FR-74 | **After the owner's merge and push, the cloud gets the new base with no separate upload step.** Two options; the owner chooses (Q15):<br>**A.** The job fetches the base from the repository's GitHub remote, with a read-only credential in Secret Manager. This is a new external connection: it needs an ADR, a G3 change request and a residency decision, because GitHub is hosted outside Australia.<br>**B.** One laptop command does the merge, the push and `sync-base` together (`sdd-cloud land F-NNN`). Merge and push are already human act 5, so no new service is needed.<br>**PROPOSAL:** B now, A later if wanted. |

### Lighter human acts

| ID | Requirement |
|---|---|
| FR-75 | **`sdd-cloud pull --at-pr-gate`** brings back every feature at its pr gate in one command, with the pictures check reminder (NFR-14). |
| FR-76 | **The intake's DLG-001 draft** (FR-65 c) lists exactly the new features. Naming them then takes one review and one commit. |

### A stop that would break the end-to-end run

| ID | Requirement |
|---|---|
| FR-77 | **A `secret-found` result caused only by synthetic identifiers** must not stop a run. Example: F-030's `srih_mentionKey` UUIDs, in `phase5-evidence.md`, part C.<br>The fix is in `.gitleaks.toml`, which is human-owned: the owner decides (Q17). Until then the release stays a person's act (runbook section 5). |

## 4. The human acts that stay, and the rule that keeps each (Source)

| # | Act | Rule |
|---|---|---|
| 1 | Approve the baseline (G0) | Governed gates: `check_gate.py`; A1 rule 8, "Never approve … or mark a gate passed". |
| 2 | Decide the constitution gate | DLG-001 `not_delegated`: "Constitution amendments". |
| 3 | Name the features in DLG-001 | `governance/decisions/**` is human-owned (AGENTS.md). |
| 4 | Review the code at the pr gate (G5), after the pictures check on the laptop | AGENTS.md: "Every merge needs a human code-owner review (G5)"; NFR-14 and Q13. |
| 5 | Merge and push | DLG-001 `not_delegated`: "Pushing, release (G7), merging to main". |

- **Only on a stop:** releasing a quarantine, deciding a reject draft, or restarting after a stop note (G10) are the owner's too. SC-11's acceptance run must need none of them; if one is needed, the evidence records it and its cause, and the run is repeated after the fix.

## 5. Out of scope for phase 6

- Any of the five human acts.
- Release (G7) and deploys.
- Push notifications: Q6 and ADR-SDDC-09 stand. The owner follows progress through `status`, `watch` and the coordinator in the chat.
- Any change to the product's own requirements.

## 6. Entry criteria: the open tasks from phases 1 to 5

| Task | Needed before | Status on 18 Dec 2026 |
|---|---|---|
| T058 final checks | the phase starts | **Closed 18 Dec 2026:** plan exit 0; secret scans clean (the run sample's input findings are false positives); residency passed. |
| T080 CPU quota | automatic starts are turned on (FR-71) | **22 Dec 2026:** the quota is 200 vCPU, below the 296 worst case (10 heavy slots, plus 3 gate suites at once). `vcpu: {max: 200}` now bounds every start (spec Q29); the gate suite run on a feature is still open. |
| T047 overnight run, then Q7 | automatic starts are turned on | Not run. |
| T057 runbook | the phase starts | **Closed 18 Dec 2026,** as changed by the owner: section 6 followed on a scratch object; sections 2, 4 and 7 read; the probe run moved to T134. |
| T036 and T072 pictures check | the end-to-end acceptance (SC-11) | One check at a pr gate not yet recorded. |
| T062 deny rules in the image | the phase starts | **Waived by the owner, 18 Dec 2026.** |

## 7. Open questions for the owner

| # | Question | Options |
|---|---|---|
| Q15 | How does the cloud get the base after a merge? | **A:** GitHub read-only. **B:** `sdd-cloud land` (PROPOSAL). |
| Q16 | How is "no real data" in an intent file checked? | **A:** an attestation line in the intent file. **B:** an agent check that stops on names, addresses or domains. **C:** both. **Answered 18 Dec 2026 ("Q16 - A"): A.** |
| Q17 | Synthetic identifiers that gitleaks' generic rule flags | **A:** `.gitleaks.toml` passes values that are exactly UUIDs. **B:** the tests stop printing whole rows. **C:** release each one by hand. **Answered 18 Dec 2026 ("Q17: A"): A.** |
| Q18 | How does DLG-001 name features? | **A:** each feature, as now. **B:** by wave, which is a policy change. **Answered 18 Dec 2026 ("Q18: B"): B;** no waves named yet ("None yet"). |
| Q19 | How long does a `usage-limit` retry wait? | **A:** a fixed wait, such as 5 hours. **B:** read the reset time, if the CLI reports it. **Answered 18 Dec 2026 ("Q19: B"): B.** |
| Q20 | The state of record in the bucket (FR-70) | ADR-SDDC-17. Possible driver changes need the owner's own OK first: `tools/sdd.py` and `tools/sdd_governed.py` are protected. **DR1 answered 18 Dec 2026 ("DR1 -OK").** |
| Q21 | Cost | Intake, C-0 and R-\* add Claude usage, and automatic starts fill slots. Is a cap per intake wanted, beyond `max_running`? **Answered 18 Dec 2026 ("Q21: no cap"): no cap.** |

## 8. Traceability: the owner's list → phase 6

| Owner's item | Requirements | Success criterion | Entry criterion |
|---|---|---|---|
| 1. The intake stage | FR-64 to FR-67, FR-76 | SC-11 | none |
| 2. Constitution and replanning as cloud jobs | FR-68, FR-69, FR-70 | SC-11, SC-12 | T057, T058 |
| 3. A switch for automatic starts | FR-70, FR-71, FR-72 | SC-11, SC-14 | T080, T047 |
| 4. Bounded automatic retries | FR-73 | SC-14 | none |
| 5. The base after a merge | FR-74 | SC-11 | none |
| Five human acts only | section 4, FR-75, FR-76 | SC-12 | T036, T072 |
| The open tasks | section 6 | none | all |
| No stop from synthetic identifiers | FR-77 | SC-11 | Q17 |

## 9. Plan outline (for G3; tasks after its OK)

In build order, tests first for each:
1. **The state of record:** FR-70, ADR-SDDC-17.
2. **Constitution and replanning:** FR-68, FR-69.
3. **Intake:** FR-64 to FR-67, FR-76.
4. **The base after a merge:** FR-74, as the owner chooses.
5. **Automatic starts:** FR-71, FR-72.
6. **Retries:** FR-73.
7. **One-command pull:** FR-75.
8. **The end-to-end acceptance on the sample repository:** SC-11. The owner runs it.

- **Driver changes:** any change to `tools/sdd.py`, `tools/sdd_governed.py` or `workflows/**` needs the owner's own OK first.
- **Proposals:** a CI workflow goes under `pipeline/proposed/`, and a change to a human-owned file is written as a proposal for the owner to apply.

## Sources used

| Path | Version | Note |
|---|---|---|
| `tools/sdd-cloud/docs/spec.md` | base `fcd499d875` | US-03, FR-16, FR-43, FR-50, NFR-14, NFR-15, Q6, Q8, Q13, section 7 |
| `governance/decisions/agent-delegation.yaml` (DLG-001) | base `fcd499d875` | `not_delegated` |
| `AGENTS.md`, `governance/prompts/A1-system-baseline.md` | base `fcd499d875` | human-owned files; G5; rule 8 |
| `governance/prompts/G04-retry-limit-and-failure.md` | 2.7.0 | the retry limit |
| `tools/sdd.py` | base `fcd499d875` | `cmd_constitution`, `cmd_merge` (C-0 and R-* merge on `advance`) |
| `tools/sdd-cloud/sdd_cloud/outcome.py`, `actions.py`, `dispatch.py` | base `fcd499d875` | no reset time recorded; no automatic start |
| `tools/sdd-cloud/docs/phase5-evidence.md` | `3a2a9b4c25` | the `srih_mentionKey` false positive |
