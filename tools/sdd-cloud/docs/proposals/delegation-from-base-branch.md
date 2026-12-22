# Proposal: the driver reads DLG-001 from the base branch (item 5b)

**Ready for review.** The coordinator's overnight retrospective of 11 Dec 2026, item 5(b).

The owner's OK came through the coordinator at about 05:00: "OK to edit tools/sdd_governed.py for item 5(b)". The repository's guard hook does not let this session write the driver's files, so the change is a patch for the owner to apply: [delegation-from-base-branch.patch](delegation-from-base-branch.patch).

## The problem (Observed in the code)

- `sdd approve --by claude-coordinator` checks the login in `sdd_governed.approver(by, name, wt)`. That calls `delegated_agent(login, wt)`, which reads DLG-001 from the **feature worktree**.
- A worktree's copy is as old as its last merge of the base branch. F-040's worktree had no DLG-001 at all, so on 10 Dec the coordinator was refused as "a bot or agent account".
- Checked with a scratch copy (Observed): the unpatched check gives `False` for a worktree older than DLG-001, even when the base branch has a valid DLG-001.

## The change

- `delegated_agent` reads DLG-001 through a new `delegation_on_base(repo)`, which returns the file as committed at HEAD of the main checkout the folder belongs to. A worktree shares its repository with the main checkout, which stays on the base branch.
- Only the committed file counts; an uncommitted edit in the main checkout does not.
- Outside git, the file is read as it is, as before.
- Nothing else in the bot check changes: the same regular expressions for `delegate_github` and `expires`, the same expiry rule, the same `BOT` pattern.

**The same pattern elsewhere, not changed (human-owned, outside the OK):** `governance/scripts/check_gate.py` `is_delegated_agent` reads DLG-001 from the folder it checks. If a gate check runs in a worktree older than DLG-001, it would refuse the coordinator's approval record the same way (Inferred, not seen).

## Tests

`tools/sdd-cloud/tests/test_delegation_from_base.py` applies the patch to a copy of the module and runs it on real git repositories. Its 6 tests check that:
- the patch applies to this branch, or is already applied;
- a worktree older than DLG-001 follows the base branch, and `approver` accepts the coordinator;
- a worktree copy does not outlast an expired DLG-001 on the base branch;
- an uncommitted DLG-001 in the main checkout does not count;
- outside git, the file is read as it is;
- other bots (`github-actions`) are still refused, and people are still accepted.

## To apply (a person, from the main checkout on the base branch)

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/delegation-from-base-branch.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/delegation-from-base-branch.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih diff -- tools/sdd_governed.py
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(sdd): the delegation check reads DLG-001 from the base branch (product owner)" -- tools/sdd_governed.py
```

The cloud job uses the driver from each run's own copy of the base branch, so the change reaches the cloud with no image rebuild, for features sent after the commit. To undo before committing, reverse-apply the same patch with `git apply -R`; after it, revert the commit.

## Sources used

| Path | Version |
|---|---|
| `tools/sdd_governed.py` (`delegated_agent`, `approver`) | base `origin/chore/sdd-factory-setup` (same as `chore/sdd-cloud`) |
| `governance/scripts/check_gate.py` (`is_delegated_agent`) | base |
