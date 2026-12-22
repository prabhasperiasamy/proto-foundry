# Proposal: driver change DR1, replanning deferred for the cloud

**Ready for review.** Phase 6, spec FR-69 and Q20; plan section 19.3; tasks T122.

The owner gave DR1 their OK on 18 Dec 2026: "DR1 -OK". The driver is the owner's to change, and this session cannot write it, so the owner applies the patch: [defer-replan.patch](defer-replan.patch).

## Why

Today `sdd merge F-NNN` launches replanning (R-F-NNN) at once, through `mark_merged` and `start_replan` in `tools/sdd.py`. So replanning always runs on the laptop. Phase 6 runs it in the cloud: after `sdd-cloud land F-NNN` (T127) merges with the variable set, the starter sends the waiting R-F-NNN to the cloud (T123).

## What it changes (27 lines in `tools/sdd.py`)

- **`mark_merged`**, which `sdd merge` and `sdd mark-merged` both use:
  - With `SDD_DEFER_REPLAN=1`, it saves R-F-NNN's state with no run, instead of launching it.
    - `sdd status` then shows R-F-NNN as `ready`, and F-NNN as `replanning ready`.
    - It writes the audit event `replan_deferred`, and prints: "Replanning R-F-NNN is ready; start it with: sdd replan F-NNN".
    - It still runs `reconcile()`, as the other merge paths do.
  - Without the variable, or with `replan: false` in `features.yml`, nothing changes.
- **A new command, `sdd replan F-NNN`,** starts the run that was recorded, with the existing `start_replan`. It refuses:
  - a feature that is not merged;
  - a replanning run that has already started or closed;
  - a replanning run the cloud holds, unless it runs inside the cloud job, which holds the lease and ignores the copy (adapter A3).

Nothing else changes: the replanning workflow, its gate, and how R-F-NNN closes and merges (on the laptop, adapter A2) are as today.

## Evidence

- **Tests:** `tools/sdd-cloud/tests/test_defer_replan_proposal.py`, 7 tests. They apply the patch to a copy of the driver and run that copy on the probe repository with the stand-in Spec Kit, which now plays `sdd-replan.yml` up to its gate. They check that:
  - the patch applies to this branch;
  - without the variable, `sdd merge` starts replanning as today;
  - with it, R-F-NNN is recorded as ready, with no run and no worktree;
  - `sdd replan F-NNN` starts it on its own branch, `sdd/R-F-NNN`;
  - in a cloud job it runs, while on the laptop the cloud's lease refuses it;
  - it refuses a feature that is not merged, and a run that has already started.
- **Before the patch** (Observed): 6 of the 7 failed. The one that passed checks today's behaviour, which must not change.
- **Not run:** the whole sdd-cloud suite against the patched driver. Auto mode refused a scratch copy of the repository with the patch applied. The step after applying it, below, runs that suite on the real driver.

## Open points for the owner

- **The variable's name:** `SDD_DEFER_REPLAN=1`, as the plan names it. Only `sdd-cloud land` (T127) will set it, so the laptop's own `sdd merge` is unchanged.
- **Wave replanning (R-W*)** is not deferred. It starts from `reconcile()` when a wave closes, which already runs on the laptop. PROPOSAL: leave it there for phase 6.

## To apply (a person, from the main checkout on the base branch)

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/defer-replan.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/defer-replan.patch
```

Then run the driver's tests, the sdd-cloud suite, on the patched driver (about 5 minutes):

```bash
cd /Users/karansai/code/stakeholder-management-rih && uv run --python 3.11 --with pytest --with pyyaml --with google-cloud-storage==3.17.3 --with google-cloud-run==0.16.3 pytest tools/sdd-cloud/tests -q -p no:cacheprovider
```

If it passes, commit:

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(sdd): DR1, sdd merge defers replanning under SDD_DEFER_REPLAN=1; sdd replan F-NNN (product owner)" -- tools/sdd.py
```

The cloud job uses the base branch's driver, so no image rebuild is needed. To undo before committing, reverse-apply the patch with `git apply -R`; after the commit, revert it.

## Sources used

| Path | Version |
|---|---|
| `tools/sdd.py` (`mark_merged`, `start_replan`, `refuse_if_cloud`, `reconcile`, `status_of`) | base `003dc1b424` (same as `chore/sdd-cloud`) |
| `workflows/sdd-replan.yml` | base |
| `tools/sdd-cloud/docs/plan.md` section 19.3 (DR1) | `chore/sdd-cloud` |
| `tools/sdd-cloud/docs/spec.md` FR-69, Q20 | `chore/sdd-cloud` |
