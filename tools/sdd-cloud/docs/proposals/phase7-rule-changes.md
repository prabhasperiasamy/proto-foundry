# Proposal: the rule changes for two approvals per wave (phase 7, P11)

**Ready for review.** This is a patch for the owner to apply: [phase7-rule-changes.patch](phase7-rule-changes.patch). It is not applied.

On 19 Dec 2026 the owner approved phase 7 (G2: "Approve with proposals"; G3: "Approve the plan"). Its part B gives each wave two approvals, one at the start and one at the end. In between, the orchestrator decides every gate, merges each feature into the wave's branch and pushes `sdd/*` branches (spec FR-83 to FR-93).

Six human-owned rules forbid that as they stand. This session cannot edit them, so the change is one patch.

## 1. What the patch changes

| File | Today | After the patch |
|---|---|---|
| `.specify/memory/constitution.md`, Article 2.1 | "Agents never approve, merge, release or change approval records." | The same sentence, with one exception, described below the table. **Version:** 1.6.0 → 2.0.0, with its amendment log row. MAJOR, because a guardrail is redefined. |
| `AGENTS.md`, Human gate | "Every merge needs a human code-owner review (G5)." | "Every merge into the base branch or `main` needs a human code-owner review (G5)." A feature's merge into its wave branch is reviewed by the independent review agent and decided by fixed rules. The owner's end-of-wave approval is the G5 for the wave. |
| `governance/prompts/A1-system-baseline.md`, rule 8 | "Never approve, merge, tag a release, change branch rules, or mark a gate passed." | The same rule, naming Article 2.1's exception. Version 2.7.0 → 2.8.0. |
| `governance/harness/guardrails.md`, GR-O1 | "Never approve, merge, release, deploy or apply infrastructure." | The same rule, naming the exception. "Enforced by" adds: the base and `main` refuse the orchestrator's credential. Version 2.7.0 → 2.8.0. |
| `governance/agentic/agent-authority-matrix.md`, Git and delivery | Alone: commit to the feature branch. Ask first: push. Never: merge. | **Alone,** under a delegation that allows wave approvals: push `sdd/*` branches, merge a feature into its wave branch, and open the wave's pull request.<br>**Never:** merge into the base or `main`. Version 2.7.0 → 2.8.0. |
| `governance/harness/context-manifest.yaml` | The plan, implement and converge stages load no design inputs. | They also load `design/**`, the design reference and sample screens (FR-97, D25). Version 2.7.0 → 2.8.0. |

**Article 2.1's exception, in full:**
- It applies only under a delegation record the owner signed that allows wave approvals.
- Fixed rules in code may approve the gates that record names.
- The orchestrator may merge a feature into its wave branch (`sdd/W<n>`) and push `sdd/*` branches.
- A model never makes these decisions itself.
- Merging into the base branch or `main`, and every release, stay a person's act.

## 2. What it changes in practice

- **On its own, nothing runs differently.** The orchestrator acts only when all three of these hold:
  - `coordination.wave_approvals` is on in `sdd-cloud.yaml`;
  - DLG-001's new version, with `wave_approvals: true`, is in the base (T147);
  - that version has not expired (T155's guard).
- **The context manifest change applies at once.** Each stage may also load `design/**`. This repository's `design/design-system.md` (theme version 3) is already the accepted design reference that constitution P21 names, so screen features may now load it by the manifest, not only through P21.
- **None of the six files is in `governance/baseline/BASELINE-MANIFEST.md`,** so the G0 baseline hashes do not change.

## 3. Before you apply it

- **Read the constitution row.** The amendment is dated 19 Dec 2026. If you apply it later, change the date in both places: the version line and the log row.
- **Open features re-check at G3.** The log row names the Constitution Check of each feature in a wave as the earliest gate to re-check. Features outside waves are unaffected.

## 4. To apply (a person, from the main checkout on the base branch)

Check that it applies:

```
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/phase7-rule-changes.patch
```

Apply it and read the change:

```
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/phase7-rule-changes.patch
```

```
git -C /Users/karansai/code/stakeholder-management-rih diff -- .specify/memory/constitution.md AGENTS.md governance/prompts/A1-system-baseline.md governance/harness/guardrails.md governance/agentic/agent-authority-matrix.md governance/harness/context-manifest.yaml
```

Commit only those six files:

```
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(governance): constitution 2.0.0 and rules for two approvals per wave (sdd-cloud phase 7, P11) (product owner)" -- .specify/memory/constitution.md AGENTS.md governance/prompts/A1-system-baseline.md governance/harness/guardrails.md governance/agentic/agent-authority-matrix.md governance/harness/context-manifest.yaml
```

To undo, reverse-apply the same patch with `git apply -R` before committing, or revert the commit afterwards.

## Tests

`tests/test_phase7_rule_changes_proposal.py` checks that:
- the patch applies to this branch, or is already in it;
- it touches the six files only;
- once applied, every exception keeps merging into the base or `main`, and releasing, a person's act;
- the version lines are bumped;
- the plan, implement and converge stages load `design/**`, and the specify stage does not.

## Sources used

| Path | Version | Hash (first 12) |
|---|---|---|
| `.specify/memory/constitution.md` | 1.6.0, base `77aa17bf57a` | `b181f3125d7d` |
| `AGENTS.md` | base `77aa17bf57a` | `477b983e4ed1` |
| `governance/prompts/A1-system-baseline.md` | 2.7.0 | `0fd0fc2549fb` |
| `governance/harness/guardrails.md` | 2.7.0 | `f113299caf37` |
| `governance/agentic/agent-authority-matrix.md` | 2.7.0 | `66d11203c91d` |
| `governance/harness/context-manifest.yaml` | 2.7.0 | `3474724f7147` |
| `tools/sdd-cloud/docs/phase7-waves-and-rich-inputs.md` | G2 and G3, 19 Dec 2026 | section 5 |
