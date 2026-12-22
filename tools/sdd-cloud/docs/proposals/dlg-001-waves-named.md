# Proposal: DLG-001 names waves (Q18: B)

**Applied.** The product owner applied this patch on the base branch on 18 Dec 2026 as `b609f236f41`, and pushed it. Observed: the committed record matches the patch exactly (`git apply --check --reverse`).

On 18 Dec 2026 the owner answered Q18 "Q18: B": DLG-001 names features by wave. Asked which of this repository's waves to name now, the owner chose "None yet".

`governance/decisions/agent-delegation.yaml` is human-owned, so the change is a patch for the owner to apply: [dlg-001-waves-named.patch](dlg-001-waves-named.patch).

## 1. What the patch changes

- **Adds** `waves_named: []` after `features_named`, with a comment: a feature is also named when its wave in `features.yml` is listed there.
- **Unchanged:** every other line. The 29 features named one by one stay named.

## 2. What it changes in practice

- **Today: nothing.** The list is empty, and no code reads `waves_named` yet.
- **From T118:** sdd-cloud reads a feature as named when it is in `features_named`, or when its wave is in `waves_named` (the starter, `coordinate`'s list and `agent_context.delegation_refusal`).
- **From T125:** an intake's DLG-001 draft names its new waves here (FR-76), so delegating a whole intake takes one line.
- Naming W2 later would delegate W2's 10 features not named today: F-009, F-013, F-029, F-036, F-038, F-041, F-044, F-046, F-047 and F-049.

## 3. What code reads (Observed)

- `delegate_github` and `expires`: the driver (`sdd_governed.delegated_agent`, by regular expression) and `check_gate.py` (by YAML). The patch keeps both lines exactly.
- `features_named`: sdd-cloud only (`coordinate.py`, `agent_context.py`). The patch keeps it exactly.
- No schema in `governance/schemas/` checks this record, so a new field is not refused.

## 4. To apply (a person, from the main checkout on the base branch)

Check that it applies:

```
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/dlg-001-waves-named.patch
```

Apply it, read the change, then commit only that file:

```
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/dlg-001-waves-named.patch
```

```
git -C /Users/karansai/code/stakeholder-management-rih diff -- governance/decisions/agent-delegation.yaml
```

```
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(governance): DLG-001 waves_named, none yet (Q18: B) (product owner)" -- governance/decisions/agent-delegation.yaml
```

To undo, reverse-apply the same patch with `git apply -R` before committing, or revert the commit afterwards.

## Tests

`tests/test_dlg001_waves_proposal.py` checks that:
- the patch applies to this branch, or is already on the base;
- every field code reads keeps its value, and the two lines the driver reads still match its regular expressions;
- `waves_named` names no wave.

## Sources used

| Path | Version | Hash (first 12) |
|---|---|---|
| `governance/decisions/agent-delegation.yaml` | commit bbbd3d08502 | 3d042f359b03 |
| `features.yml` | commit ab961b7a57a | 3b3e0837f49a |
| `tools/sdd-cloud/docs/spec.md` (Q18, FR-71, FR-76) | commit d9df25261c3 | edee2f12636e |
