# Proposal: DLG-001 allows two approvals per wave (phase 7, P11)

**Ready for review.** This is a patch for the owner to apply: [dlg-001-wave-approvals.patch](dlg-001-wave-approvals.patch). It is not applied.

Phase 7's part B lets the orchestrator act between a wave's start approval and its end approval (spec FR-83 to FR-93; G2 and G3, 19 Dec 2026). sdd-cloud refuses every part B action unless the base's delegation record allows it and has not expired (FR-84, T155's guard). `governance/decisions/agent-delegation.yaml` is human-owned, so the change is a patch.

Apply it with, or after, [phase7-rule-changes.md](phase7-rule-changes.md). The constitution's Article 2.1 exception names this record.

## 1. What the patch changes

- **Adds `wave_approvals: true`** and `wave_approvals_scope`. For each wave in `waves_named`, between the owner's two approvals, the coordinator job may do the following, by fixed rules in code, never by the model:
  - decide the spec, plan, tasks, convergence, pr and replan gates, rejecting as well as approving;
  - merge a feature whose pr gate it approved into the wave branch `sdd/W<n>`;
  - push `sdd/*` branches with the GitHub App's credential;
  - open the wave's pull request into the base.

  It never decides the constitution gate, never merges into the base or `main`, never releases or deploys, and never records a start or end approval.
- **`not_delegated`:** "Pushing" becomes "Pushing any branch outside sdd/\*", and "merging to main" becomes "merging into the base branch or main".
- **`compensating_controls`:** the owner reviews every delegated decision before any push to the base or `main`. Under wave approvals, that review is the end approval of the wave, and branch rules refuse the agent's credential on both.
- **`cloud_job_approvals`:** one sentence points to `wave_approvals_scope`.
- **Dates:**
  - `approved_on` becomes 19 Dec 2026;
  - `expires` becomes **31 Mar 2027, a PROPOSAL.** It is your date to set; today's record expires on 31 Dec 2026.

  Change both dates if you apply the patch later or want another expiry.
- **Unchanged:** `features_named`, `waves_named` (still empty), `delegate_github` and every other field.

## 2. What it changes in practice

- **With `wave_approvals` off in `sdd-cloud.yaml`, nothing changes.**
- **With it on,** a wave can start only once it is named in `waves_named`. Your `sdd-cloud wave approve-start` names it (T169).
- **The driver and `check_gate.py` read only `delegate_github` and `expires`.** The patch keeps both lines in the same form, so their checks still match. The later expiry also extends the existing delegation of the named features' gates.

## 3. To apply (a person, from the main checkout on the base branch)

Check that it applies:

```
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/dlg-001-wave-approvals.patch
```

Apply it and read the change, including the two dates:

```
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/dlg-001-wave-approvals.patch
```

```
git -C /Users/karansai/code/stakeholder-management-rih diff -- governance/decisions/agent-delegation.yaml
```

Commit only that file:

```
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(governance): DLG-001 allows two approvals per wave (sdd-cloud phase 7, P11) (product owner)" -- governance/decisions/agent-delegation.yaml
```

To undo, reverse-apply the same patch with `git apply -R` before committing, or revert the commit afterwards. Without `wave_approvals: true`, every part B action is refused.

## Tests

`tests/test_dlg001_wave_approvals_proposal.py` checks that:
- the patch applies to this branch, or is already in it;
- the patched record passes T155's guard, and today's record does not;
- the two lines the driver reads still match its regular expressions;
- every field code reads keeps its value.

## Sources used

| Path | Version | Note |
|---|---|---|
| `governance/decisions/agent-delegation.yaml` | base `77aa17bf57a` | `waves_named`, `not_delegated`, `cloud_job_approvals`, `expires` |
| `tools/sdd-cloud/docs/phase7-waves-and-rich-inputs.md` | G2 and G3, 19 Dec 2026 | FR-83 to FR-93; section 5, change 3 |
| `tools/sdd-cloud/docs/plan.md` | section 20, G3 | P11, P14 |
