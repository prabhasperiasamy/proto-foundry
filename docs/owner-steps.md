# Steps only the owner can take in this repository

The agent that assembled this repository works under the product repository's rules, which forbid it writing any file named `AGENTS.md`, `.gitleaks.toml` or anything under `.claude/`, in any folder. These three changes are therefore yours. Each is small. Run them from this folder.

## 1. Put the engine's AGENTS.md in place

`CLAUDE.md` imports `@AGENTS.md`, which does not exist yet; the drafted text is in `docs/AGENTS.proposed.md`.

```bash
git -C /Users/karansai/code/proto-foundry/proto-foundry mv docs/AGENTS.proposed.md AGENTS.md
```

Then delete the first quoted paragraph of `AGENTS.md` (the one that starts "PROPOSAL, 22 Dec 2026") and commit.

## 2. Let gitleaks pass on the library's manifest

`gitleaks dir . --config .gitleaks.toml` reports four findings, all in `library/MANIFEST.json`: the SHA-256 of a library file, 64 hexadecimal characters, which the generic key rule mistakes for a secret (Observed 22 Dec 2026: lines 214, 224, 225 and 267). In the product repository the library sat under another folder name, so this did not show. Append this block to `.gitleaks.toml`, then run the scan again; it should report no leaks.

```toml
# The engine repository (22 Dec 2026): the library's MANIFEST.json lists each library file with its
# SHA-256, and four of those 64-hex-character values trip the generic rule. Only that rule, only that
# file, and only when the whole value flagged is one SHA-256 digest.
[[allowlists]]
description = "A library file hash in library/MANIFEST.json is not a secret"
targetRules = ["generic-api-key"]
paths = ['''^library/MANIFEST\.json$''']
regexTarget = "secret"
regexes = ['''^[0-9a-f]{64}$''']
```

## 3. Align the hooks' protected list with the engine

`.claude/hooks/protected_paths.py` is the product's copy. Its `PROTECTED` list names `tools/sdd.py`, `tools/sdd_governed.py`, `tools/agent_stage.py`, `workflows/**`, `prompts/**`, `features.yml` and `agent.env` as human-owned, which in a product they are. In this repository they are the engine's source, the files agents change through reviewed commits. Before an agent builds here, replace those seven entries with the engine's human-owned files from `AGENTS.md`: `LICENSE`, `VERSION`, `library/00-governance/**`. Keep `AGENTS.md`, `CLAUDE.md`, `.claude/**` and `.github/**`. The comment above the list says why each is there; keep it true.

`governance/scripts/test_hooks.py` exercises the hooks; run it after the change:

```bash
cd /Users/karansai/code/proto-foundry/proto-foundry && python3 governance/scripts/test_hooks.py
```

Since commit 514ac69 the root copy of this hook is the engine's own, so `engine-manifest.yaml` lists it under `product`: the installer never copies it into a product, and a product keeps the hook it has (the library copy under `library/H-enforcement-configs/claude-code/`).
