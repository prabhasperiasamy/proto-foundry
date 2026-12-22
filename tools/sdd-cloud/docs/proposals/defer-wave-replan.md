# Proposal: driver change DR2, a wave's replanning deferred for the cloud

**Ready for review.** Phase 6, spec FR-69; tasks T141. It follows DR1 ([defer-replan.md](defer-replan.md)).

The owner gave DR2 their OK on 19 Dec 2026, answering the question "Should I change the driver so landing a wave's last replan doesn't start R-W<n> on the laptop?" with "Yes, change it". The driver is the owner's to change, and this session cannot write it, so the owner applies the patch: [defer-wave-replan.patch](defer-wave-replan.patch).

## Why

When the last feature of a wave closes, `reconcile()` in `tools/sdd.py` launches the wave's replanning (R-W<n>) at once, through `settle_waves` and `start_wave_replan`. `sdd-cloud land R-F-NNN` closes that feature, so the laptop ran Claude for the wave's replanning. DR1 deferred only a feature's replanning, and its proposal left the wave's on the laptop for phase 6.

## What it changes (22 lines in `tools/sdd.py`)

- **`settle_waves`:**
  - With `SDD_DEFER_REPLAN=1`, when a wave's last feature closes, it saves R-W<n>'s state with no run, instead of launching it.
    - `sdd status` then shows R-W<n> as `ready`.
    - It writes the audit event `wave_replan_deferred`, and prints: "Wave replanning R-W<n> is ready; start it with: sdd replan W<n>".
    - Once that state exists, no later `reconcile()` launches it, with or without the variable.
  - Without the variable, or with `replan: false`, nothing changes.
- **`sdd replan`** also takes a wave id. `sdd replan W<n>` starts the recorded run with the existing `start_wave_replan`. It refuses:
  - a wave whose features are not all closed (nothing is recorded yet);
  - a run that has already started or closed;
  - a run the cloud holds, unless it runs inside the cloud job (adapter A3).

Nothing else changes. The wave workflow, `workflows/sdd-wave-replan.yml`, still marks its gate manual, so the owner decides it. Closing R-W<n> still merges it into the base on the laptop (adapter A2), and still closes the wave.

## The sdd-cloud side (committed with this proposal, T141)

- **The starter** sends a ready R-W<n> to the cloud, as it sends R-F-NNN. The job already runs `sdd replan <id without R->`, so it runs `sdd replan W<n>`.
- **`land`, `pull` and `decide`** already take any R- id. `land R-W<n>` closes the wave.
- **The stand-in Spec Kit** plays `sdd-wave-replan.yml`, with its manual gate.
- Before DR2 is applied, the starter never sees a ready R-W<n>, so this changes nothing.

## Evidence

**Tests:** `tools/sdd-cloud/tests/test_defer_wave_replan_proposal.py`, 9 tests. They apply the patch to a copy of the driver and run that copy. On the probe repository, they check that:
- the patch applies to this branch;
- without the variable, closing the wave's last feature starts R-W1 as today;
- with it, R-W1 is recorded as ready, with no run and no worktree, and the wave stays open;
- a later driver command without the variable does not start it;
- `sdd replan W1` starts it on its own branch, `sdd/R-W1`;
- in a cloud job it runs, while on the laptop the cloud's lease refuses it;
- it refuses a wave with features still open;
- closing R-W1 closes the wave.

One more test runs the phase 6 end-to-end flow on the patched driver, past where `test_phase6_end_to_end.py` stops:
1. the owner lands R-F-900;
2. R-W1 is ready on the laptop, and no stage starts there;
3. the starter sends R-W1 to the cloud, where it stops at its gate;
4. the owner approves the gate, then pulls and lands R-W1;
5. the wave is closed, and the remote has the base.

**Before the patch** (Observed, 19 Dec 2026): 7 of the 9 failed. The two that passed check behaviour that must not change: today's start without the variable, and closing R-W1 closing the wave.

**Not run:** the whole sdd-cloud suite against the patched driver. As with DR1, the step after applying the patch runs it on the real driver.

## Open point for the owner

The wave's replanning gate stays yours: the workflow marks it manual. PROPOSAL: keep it that way, since it shapes the next wave's foundation. It is not one of SC-11's five acts, which end at the first wave's pr gate.

## To apply (a person, from the main checkout on the base branch)

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/defer-wave-replan.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/defer-wave-replan.patch
```

Then run the sdd-cloud suite on the patched driver (about 6 minutes):

```bash
cd /Users/karansai/code/stakeholder-management-rih && uv run --python 3.11 --with pytest --with pyyaml --with google-cloud-storage==3.17.3 --with google-cloud-run==0.16.3 pytest tools/sdd-cloud/tests -q -p no:cacheprovider
```

If it passes, commit:

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(sdd): DR2, a wave's replanning is deferred under SDD_DEFER_REPLAN=1 and started by sdd replan (product owner)" -- tools/sdd.py
```

Apply it after merging `chore/sdd-cloud`, which carries the tests and the starter change. The cloud job uses the base branch's driver, so no image rebuild is needed. To undo before committing, reverse-apply the patch with `git apply -R`; after the commit, revert it.

## Sources used

| Path | Version |
|---|---|
| `tools/sdd.py` (`settle_waves`, `start_wave_replan`, `cmd_replan`, `close_pseudo`, `reconcile`, `status_of`) | base, with DR1 (`7c0a0c5eff4`) |
| `workflows/sdd-wave-replan.yml` (its gate: `--manual "replan"`) | base |
| `tools/sdd-cloud/docs/proposals/defer-replan.md` (DR1) | `chore/sdd-cloud` |
| `tools/sdd-cloud/docs/spec.md` FR-69 | `chore/sdd-cloud` |
