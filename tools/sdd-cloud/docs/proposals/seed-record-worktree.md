# Proposal: `sdd seed-record F-NNN --worktree <train folder>` (sdd-cloud part D, FR-63)

**Ready for review.** The owner chose this on 11 Dec 2026, asked in the sdd-cloud session's chat how a merge train's throwaway branches get their seed records: "Driver patch (Recommended)".

## Why

- A merge train (`sdd-cloud train F-A F-B`) builds one throwaway branch per feature, in order: a car.
  - Car 2 is F-B with car 1 merged in, so F-B's pack version moves after F-A's.
  - The car's seeds are then regenerated with the new version.
- A seed loads only with an approved review record that names its hash (threat T-30). Without records, a car's tests that load the seeds are skipped or fail, so its result could not count for a gate.
- WVR-SEED-01 says that for a version-only seed "the coordinator agent writes the review record through the driver, never by hand".
  - `sdd seed-record F-NNN` writes only in the feature's own worktree, from the driver's state.
  - A car has its own folder, so the driver needs to be told where the car is.

## What it adds (`tools/sdd.py`, 61 lines of patch)

- **`--worktree FOLDER`** on `seed-record`: the same check and the same record, in that folder instead of the feature's worktree. The record and its commit stay on the car's throwaway branch.
- **It refuses, writing nothing,** unless:
  - the folder is under `.sdd/trains/`;
  - the folder is on a branch `sdd-train/<train>/<n>-F-NNN` for the feature named.
  - So `--worktree` never reaches a feature's own worktree or the main checkout.
- **The audit event** `seed_record_written` names the folder.
- **Unchanged:**
  - without `--worktree`, the command works as before;
  - the refusals (held by the cloud, running) and every check of `tools/sdd_seed_record.py`;
  - the seed-review check.

## Evidence

- **Tests:** `tools/sdd-cloud/tests/test_seed_record_worktree_proposal.py`, 6 tests. They apply the patch to a copy of the driver as the base branch has it (this branch's driver plus the item 8 and pr-gate patches), then run the real driver on synthetic seeds. They check that:
  - the patch applies;
  - a version-only seed in a train folder gets a committed record that the seed check, done step by step, accepts. Nothing changes outside the train branch, and the audit event names the folder;
  - a folder outside `.sdd/trains/` is refused;
  - a train folder of another feature is refused;
  - without `--worktree`, a train folder is never touched.
- **It applies to the base branch's driver** (`chore/sdd-factory-setup` at `80931e4a98`), checked with `git apply --check` in a scratch copy (Observed, 11 Dec 2026).
- **Found while testing; not changed here:** when a feature has no worktree in the driver's state, `seed-record` without `--worktree` reads `Path("")` as the folder it runs in, and checks the seeds there. It writes only for a version-only seed that lacks its record, so the effect is small. A one-line refusal would close it, if the owner wants that.

## Until it is applied

`sdd-cloud train` still builds and runs the cars that need no seed record. A car whose merge needs the driver's seed record stops before its suite. The report names this patch.

## To apply (a person, from the main checkout on the base branch)

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/seed-record-worktree.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/seed-record-worktree.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(sdd): sdd seed-record --worktree for merge-train cars (product owner)" -- tools/sdd.py
```

The cloud jobs use the base branch's driver, so no image rebuild is needed. To take the change back before the commit, check out `tools/sdd.py` again in the main checkout.

## Sources used

| Path | Version |
|---|---|
| `governance/decisions/WVR-SEED-01-version-only-seed-records.md` | base `80931e4a98` |
| `tools/sdd.py` (`cmd_seed_record`), `tools/sdd_seed_record.py` | base `80931e4a98` |
| `tools/sdd-cloud/docs/spec.md` FR-63 | `chore/sdd-cloud` HEAD |
