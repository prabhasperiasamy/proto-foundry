# Proposal: DLG-001 wording for approvals in the cloud

**Applied.** The product owner applied this patch on the base branch on 10 Dec 2026 as `9b0cd8284`, and pushed it. Observed: the committed record matches the patched copy exactly.

The owner asked for this draft on 10 Dec 2026 ("Yes, draft it", answering "Shall I draft the DLG-001 wording that lets the cloud job approve?").

`governance/decisions/agent-delegation.yaml` is human-owned, so the change is a patch for the owner to apply: [dlg-001-cloud-approvals.patch](dlg-001-cloud-approvals.patch).

## 1. What the patch changes

| Part | Change |
|---|---|
| `compensating_controls` | Two new controls. First, in the cloud, fixed rules in code decide the approval and the model only drafts; each decision is logged. Second, how the owner stops it: `sdd-cloud hold F-NNN` stops a feature at once, and a record change reaches a feature only when it is next sent (section 3). |
| `sdd_cloud_helper` → `sdd_cloud` | The T036 helper's `stage`, `approve` and `reject` are retired, because since 10 Dec `run` and `decide` start the job themselves. The delegate may run the sdd-cloud commands for **all named features**; today the record lists them for F-033 and F-035 only. |
| `cloud_job_approvals` (new) | When the coordinator job may approve in the cloud, as `claude-coordinator`, and what it never does. The rules are the same ones delegated mode checks (T052). |

**Unchanged:** `features_named`, `expires`, the delegate fields, `not_delegated`, `temporarily_overrides`, `approved_on`.

## 2. What code reads, and what only people read (Observed)

- `delegate_github` and `expires`: the driver (`sdd_governed.delegated_agent`, by regular expression) and `check_gate.py` (by YAML). The patch keeps both lines exactly.
- `features_named`: sdd-cloud (`agent_context.delegation_refusal`, and the `coordinate` list that `run` writes for the dispatcher).
- `cloud_job_approvals` and `sdd_cloud`: no code reads them. They are the owner's written authority.

**PROPOSAL:** make delegated mode also refuse unless DLG-001 has `cloud_job_approvals`.
- Today the only switch is `coordination: {mode: delegated}` in `sdd-cloud.yaml`, which is not a human-owned file, so an agent could commit it.
- With the check, both the owner's record and that setting would be needed.
- It ships with the same image rebuild that deploys delegated mode.

## 3. Facts the wording reflects (Observed in code)

- **A feature in the cloud keeps the base branch it was sent with.**
  - The coordinator job rebuilds the gate from the run's own input bundle (`coordinate.restore_gate`).
  - In delegated mode it queues the next stage from that same copy (`delegated.queue_next_stage`).
  - So an edit to DLG-001 or `sdd-cloud.yaml` reaches a feature only when it is next sent from the laptop.
  - `sdd-cloud hold` takes effect at once: it is read from the bucket before anything else.
  - The expiry is checked against the date at every gate.
- **A convergence gate with open tasks never passes in the cloud.**
  - Its review pack always lists a blocking check ("a person must approve them before they are built"), so the job refuses it.
  - It passes by itself only when every task is ticked, and then there is nothing to approve.
  - The record names convergence because the code does. In practice those gates wait for the coordinator on the laptop.

## 4. For the owner to decide

1. **Command rights for all named features**, as drafted, or keep a list.
2. **The expiry, 18 Dec 2026.** After it, the cloud job stops approving and drafts only.
3. **When to apply it.**
   - Applying it before your T050 verdict grants nothing yet: it applies only once the delegated image is deployed and `mode: delegated` is set.
   - It does retire the helper's `stage`, `approve` and `reject` at once, which matches what the base now needs.
4. **The PROPOSAL in section 2.**

## 5. To apply (a person, from the main checkout on the base branch)

Check that it applies:

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/dlg-001-cloud-approvals.patch
```

Apply it:

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/dlg-001-cloud-approvals.patch
```

Read the result:

```bash
git -C /Users/karansai/code/stakeholder-management-rih diff -- governance/decisions/agent-delegation.yaml
```

Commit it:

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(governance): DLG-001 cloud approvals wording; the T036 helper's stage, approve and reject retired (product owner)" -- governance/decisions/agent-delegation.yaml
```

To undo, reverse-apply the same patch with `git apply -R` before committing, or revert the commit afterwards.

## Tests

`tools/sdd-cloud/tests/test_dlg001_proposal.py` checks three things:
- the patch applies to this branch, or is already applied;
- `delegate_github`, `expires` and `features_named` keep their values, and the two lines the driver reads still match its regular expressions;
- `cloud_job_approvals` names every gate in `delegated.CLOUD_GATES`, and says the job never decides the pr or constitution gate.

## Sources used

| Path | Version |
|---|---|
| `governance/decisions/agent-delegation.yaml` (DLG-001) | base `be97c9125` |
| `tools/sdd_governed.py` (`delegated_agent`) | base `be97c9125` |
| `governance/scripts/check_gate.py` (`is_delegated_agent`) | base `be97c9125` |
| `tools/sdd-cloud/sdd_cloud/delegated.py`, `agent_context.py`, `coordinate.py` | `chore/sdd-cloud`, the same as base `be97c9125` |
