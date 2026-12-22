# Proposal: gitleaks passes a value that is exactly one UUID (Q17: A)

**Applied.** The product owner applied this patch on the base branch on 18 Dec 2026 as `83a62d700cd`, and pushed it. Observed: the committed file matches the patch exactly (`git apply --check --reverse`).

On 18 Dec 2026 the owner answered Q17 "Q17: A": `.gitleaks.toml` lets the generic rule pass values that are exactly UUIDs.

`.gitleaks.toml` is human-owned, so the change is a patch for the owner to apply: [gitleaks-synthetic-uuids.patch](gitleaks-synthetic-uuids.patch).

## 1. Why

- In one cloud run, `generic-api-key` flagged 22 synthetic mention keys in the feature's test log. Each was a version 5 UUID made from synthetic data (`phase5-evidence.md`, part C).
- The cloud job scans its own outputs with the same rules before upload. So a run whose test log prints those rows ends `secret-found`, with its outputs quarantined, and only the owner can release them. F-030 is at risk.

## 2. What the patch changes

- **Adds** one allowlist at the end of `.gitleaks.toml`:
  - it applies to `generic-api-key` only;
  - it passes a flagged value only when the whole value is one UUID (`^…$`).
- **Unchanged:** every other rule, and the existing allowlists.

## 3. What still counts (Observed in this session, gitleaks 8.30.1)

| The value | Today | With the patch |
|---|---|---|
| A key whose value is exactly one UUID | flagged by `generic-api-key` | passes |
| The same with one character before the UUID | flagged | flagged |
| A key-like random value | flagged | flagged |
| `heroku_api_key = "<a UUID>"` | flagged by `heroku-api-key` | flagged by `heroku-api-key` |

**What it gives up:** a real secret that is exactly one UUID, and that no vendor rule covers, would pass the generic rule. gitleaks' vendor rules for UUID-shaped keys, such as Heroku's, still catch theirs.

## 4. When it takes effect

- **On the laptop:** at once, for every scan that reads `.gitleaks.toml`.
- **In the cloud:** the job reads `.gitleaks.toml` from the run's base commit (`redact.scan_config`). A feature already in the cloud keeps the base it was sent with, so it gets the change only when it is next sent from the laptop.

## 5. To apply (a person, from the main checkout on the base branch)

Check that it applies:

```
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/gitleaks-synthetic-uuids.patch
```

Apply it, read the change, then commit only that file:

```
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/gitleaks-synthetic-uuids.patch
```

```
git -C /Users/karansai/code/stakeholder-management-rih diff -- .gitleaks.toml
```

```
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(security): gitleaks passes a value that is exactly one UUID (Q17: A) (product owner)" -- .gitleaks.toml
```

To undo, reverse-apply the same patch with `git apply -R` before committing, or revert the commit afterwards.

## Tests

`tests/test_gitleaks_uuid_proposal.py` runs the cloud job's own scan (`redact.scan_archive`) on a state archive like the flagged one. It checks:
- the patch applies to this branch, or is already on the base;
- today's rules flag a key whose value is one UUID;
- the patched rules pass it, and still flag:
  - a UUID with anything around it;
  - a key-like secret;
  - a Heroku key.

Every value is made at run time, so no secret-looking text is committed.

## Sources used

| Path | Version | Hash (first 12) |
|---|---|---|
| `.gitleaks.toml` | commit c5f56345335 | 4854430f9b20 |
| `tools/sdd-cloud/docs/phase5-evidence.md` (part C) | commit b058de9b760 | d9b41e6947dd |
| `tools/sdd-cloud/sdd_cloud/redact.py` | commit 8ac882aec51 | 588fac580868 |
