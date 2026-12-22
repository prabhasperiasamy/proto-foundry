# Proposal: `sdd seed-record F-NNN` under WVR-SEED-01 (item 8)

**Ready for review.** The coordinator's overnight retrospective of 11 Dec 2026, item 8.

The owner approved waiver WVR-SEED-01 on the base branch (08ad4f58ab, 11 Dec 04:37). It says that for a version-only seed "the coordinator agent writes the review record through the driver, never by hand", and that until the driver command exists the owner commits each record. This patch is that driver command. The driver is the owner's to change, and this session cannot write it, so the owner applies the patch: [seed-record-command.patch](seed-record-command.patch).

## What it adds

- `tools/sdd_seed_record.py`, a new driver module, and `sdd seed-record F-NNN` in `tools/sdd.py` (29 lines).
- **The command refuses, and writes nothing,** when:
  - the feature is held by the cloud, is running, or has no worktree;
  - WVR-SEED-01 is not on the base branch, it is past 31 Mar 2027, or F-036's G4 record (`governance/approvals/036-*/G4.yaml`) is on the base branch.
- **For each seed** (`sys-001.json` in the log's `entries`, and `sys-001-changes.json` in `changeRecordGenerations`), with the generation the seed names:
  1. **Already approved in the generation log:** nothing to do.
  2. **The log's `seedSha256` is not the file's hash:** refused, because the seed changed after generation.
  3. **A file is already at the record path:** refused. A person's record is never overwritten.
  4. **Find the approved generation** by following `regenerationOf` back. Its record is checked as the seed-review check checks it: it exists, its hash is the logged hash, it says `outcome: approved`, and its `seedSha256` names that generation's seed. If not, refused.
  5. **Find that approved seed's bytes** by their hash, on the base branch or in the repository's history. If they are not found, refused.
  6. **Compare** the two files with only `packVersion` and the generation id (`generationId`, or `generation.reviewRecordId` for the change records) masked. Each must appear exactly once; every other byte must be equal. If not, refused: "the product owner reviews it".
- **Only if every seed passes,** it writes each record at the path the generator chose:
  - **The record's fields:** `reviewer: claude-coordinator`, `waiver: WVR-SEED-01`, `relies_on` (the earlier record), `relies_on_sha256`, both seed hashes, `compare` and `checked`. `outcome` and `seedSha256` are unquoted, as the check reads them.
  - **The log:** it sets the entry's review to the values the generator's `readReviewAt` would set, in the generator's own form (compact JSON, keys sorted).
  - **The commit:** only the records and the log, as `chore(F-NNN): seed review record under WVR-SEED-01 (claude-coordinator)`, and an audit event `seed_record_written`.
- **The seed-review check (threat T-30) is unchanged.** It still refuses any seed without a matching approved record.

## Evidence

- **Tests:** `tools/sdd-cloud/tests/test_seed_record_proposal.py`, 9 tests. They apply the patch to a copy of the driver and run it on synthetic seeds in real git repositories. They check that:
  - the patch applies;
  - a version-only seed gets a committed record that the check, done step by step in Python, accepts;
  - any other change is refused and nothing is written;
  - an earlier generation that is not approved is refused;
  - a file at the record path is not overwritten;
  - a second run does nothing;
  - nothing is written after the waiver ends;
  - the change-records seed is masked on its review id;
  - the driver shows the command's help.
- **On the base branch's real seed (Observed, in a scratch copy):**
  - `sys-001.json` GEN-024 (pack 2.18.0), regenerated with only the version and id changed, got its record.
  - The same with one more byte changed in the records was refused: "differs from the seed approved as GEN-024 in more than the pack version and the generation id".
  - `packVersion`, `generationId` and `reviewRecordId` each appear exactly once in the real seeds.

## Open points for the owner

- **Who runs it:** any user of the driver can run it, and the record always names claude-coordinator under WVR-SEED-01. PROPOSAL: leave it so; the waiver names the coordinator as the writer, and the commit is on the feature branch for review at the gate.
- **The commit's author** is the laptop's git identity, as for other driver commits; the record names the reviewer.

## To apply (a person, from the main checkout on the base branch)

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/seed-record-command.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/seed-record-command.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih add tools/sdd_seed_record.py tools/sdd.py
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(sdd): sdd seed-record under WVR-SEED-01 (product owner)" -- tools/sdd_seed_record.py tools/sdd.py
```

After the commit, the coordinator runs `uv run tools/sdd.py seed-record F-NNN` when a pack raise stops on a seed review. The cloud job uses the base branch's driver, so no image rebuild is needed. To undo before committing, reverse-apply the patch with `git apply -R`; after it, revert the commit.

## Sources used

| Path | Version |
|---|---|
| `governance/decisions/WVR-SEED-01-version-only-seed-records.md` | base `08ad4f58ab` |
| `mocks/shared/seed-review-check.ts` (`assertSeedReviewed`) | base |
| `data/synthetic/directory/generate-directory.ts` (`readReviewAt`) | base |
| `data/synthetic/directory/generation-log.json`, `data/synthetic/seeds/sys-001*.json` | base |
| `tools/sdd.py` | base (same as `chore/sdd-cloud`) |
