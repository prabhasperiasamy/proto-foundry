# Changelog

## 0.1.0 (22 December 2026): assembled

- The driver, the cloud module and the governed SDD library brought together from three repositories (`docs/sources.md`), as a flat copy of each source commit.
- The root keeps a product's paths (README, "Why the root looks like a product").
- `engine-manifest.yaml`: the first split of installed files into verbatim, adapted and product, from a hash comparison of the SRIH repository against the library.
- Not yet: the lock-file installer; the history; the two cloud-module changes the proposal names; the sample product at the root in place of SRIH's example settings.

- The cloud module's suite, run here on 22 Dec 2026: 1,041 passed, 12 skipped, 8 failed and 13 errors in 1,074 tests (10 min 28 s). Every failure is one of three kinds, none a fault in the module: (a) 16 tests in `test_dlg001_proposal.py`, `test_dlg001_wave_approvals_proposal.py`, `test_dlg001_waves_proposal.py` and `test_phase7_rule_changes_proposal.py` read the product's DLG-001, constitution and `AGENTS.md` to check the owner's patches are applied: product-side checks, which the proposal moves to the product (section 5, "driver patches"); (b) 2 tests in `test_driver_adapter.py` run `git show 7203d19:tools/sdd.py`, the driver before the cloud adapter, which this repository's history does not hold until step 5; (c) 3 tests in `test_image_build.py` read the root's `.gcloudignore` and the tracked file list: `.gcloudignore` was then copied in (2 pass), and the third passes once the files are committed. The remaining 1,041 (the round trip, dispatcher, gate suite, train, merge step, coordinator, waves, intake, pushes, the two end-to-end flows on the sample repository) pass unchanged.
- `tests/e2e.sh` and `tests/e2e-wave.sh` remove `governance/` from their sandbox copy, because the engine's root carries the library's gate checker and the driver treats any repository that has it as governed.

Open items carried from the assembly (the owner's, in `docs/owner-steps.md`):

- `AGENTS.md` is drafted at `docs/AGENTS.proposed.md`; `CLAUDE.md` imports it, so it has to move into place.
- `gitleaks` reports four false positives in `library/MANIFEST.json` (file hashes) until the allowlist block in `docs/owner-steps.md` is added to `.gitleaks.toml`.
- `.claude/hooks/protected_paths.py` still protects the product's list (driver, workflows, prompts), which here are the files agents change; align it with `AGENTS.md` before agents build in this repository.
- The 40 `adapted_decision_pending` files in `engine-manifest.yaml`: port each change into `library/`, or mark the file seeded.
- The driver's end-to-end tests came from the orchestrator and were written for its older driver (1,297 lines against 1,763 here). Observed 22 Dec 2026: on the orchestrator's own driver `tests/e2e.sh` passes all 57 checks; on the driver here it passes the first 12 (manifest, constitution gate, roadmap, wave ordering, the spec gate stop) and fails from the constitution amendment and the spec revise round on, then aborts; `tests/e2e-wave.sh` passes 9 and fails 6 (the guided wave no longer completes with the fake agent); `tests/e2e-governed.sh` (with `SDD_LIBRARY` set to `library/`) passes its first 7 checks and stops where the driver's independent review, which the fake agent does not play, blocks the constitution approval. The driver evolved in the product repository without these tests. Bringing them up to the current driver is its own task; until then they are not evidence for a driver change.
