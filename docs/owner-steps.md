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

## 4. Sync the library's own copies from the neutral templates (24 Dec 2026)

Four library files still carry the first product's text, and the hook refuses an agent's write to them (their names are protected everywhere). `sdd-engine init` already uses the neutral copies under `tools/sdd_init_templates/`; these commands make the library say the same. Run them from the engine root.

```bash
cp /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_init_templates/library-A2-neutral.md /Users/karansai/code/proto-foundry/proto-foundry/library/A-foundation-instructions/A2-AGENTS.md
```
```bash
cp /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_init_templates/constitution-neutral.md /Users/karansai/code/proto-foundry/proto-foundry/library/J-agentic-harness/.specify/memory/constitution.md
```
```bash
cp /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_init_templates/library-neutral/spectral.yaml /Users/karansai/code/proto-foundry/proto-foundry/library/H-enforcement-configs/policy-as-code/.spectral.yaml
```
```bash
cp /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_init_templates/library-neutral/gitleaks.toml /Users/karansai/code/proto-foundry/proto-foundry/library/H-enforcement-configs/policy-as-code/.gitleaks.toml
```
The engine root's own `.gitleaks.toml` can take the same neutral copy; the engine repository has no synthetic data folders, so the first product's allowlists do no work here:
```bash
cp /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_init_templates/library-neutral/gitleaks.toml /Users/karansai/code/proto-foundry/proto-foundry/.gitleaks.toml
```
The governance charter names the first product in one sentence (line 8 of `library/K-standards-and-semantics/governance/charter.md`). Replace that sentence with the product-neutral one:
```bash
python3 -c "import re,pathlib; p=pathlib.Path('/Users/karansai/code/proto-foundry/proto-foundry/library/K-standards-and-semantics/governance/charter.md'); s=p.read_text(); s=re.sub(r'^The Stakeholder Relationship Intelligence Hub \(SRIH\) product:.*$', 'The product this repository builds: its applications, services, connectors, data stores, reporting, integrations, and the agents that help build them.', s, count=1, flags=re.M); p.write_text(s)"
```
Then check and commit:
```bash
cd /Users/karansai/code/proto-foundry/proto-foundry && python3 governance/scripts/test_hooks.py && gitleaks dir . --config .gitleaks.toml --no-banner && uv run --quiet --python 3.11 --with pytest --with pyyaml pytest tests/test_sdd_init.py -q -p no:cacheprovider
```
```bash
cd /Users/karansai/code/proto-foundry/proto-foundry && git add library/A-foundation-instructions/A2-AGENTS.md library/J-agentic-harness/.specify/memory/constitution.md library/H-enforcement-configs/policy-as-code/.spectral.yaml library/H-enforcement-configs/policy-as-code/.gitleaks.toml .gitleaks.toml library/K-standards-and-semantics/governance/charter.md && git commit -m "library: product-neutral AGENTS and constitution templates, policy files and charter (synced from tools/sdd_init_templates)"
```
After this, remove `.spectral.yaml`, `.gitleaks.toml` and `governance/charter.md` from `pending_owner_sync` in `tests/test_sdd_init.py`, so the residue test guards them too.

## 5. The gate watch rule after ENG-01 (24 Dec 2026)

ENG-01 moved the gate watch into the cloud's `sdd-pass` job. The neutral template says so; the library's `A2-AGENTS.md` is a protected name, so the owner copies it again (the same command as step 4):

```bash
cp /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_init_templates/library-A2-neutral.md /Users/karansai/code/proto-foundry/proto-foundry/library/A-foundation-instructions/A2-AGENTS.md
```

The first product's `AGENTS.md` keeps its own rule, "Coordinating features under a delegation (gate watch)", with the laptop alarm. This replaces that one bullet (and its sub-bullets) with the template's "The gate watch" bullet, and changes nothing else in the file:

```bash
python3 -c "import re,pathlib; t=pathlib.Path('/Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_init_templates/library-A2-neutral.md').read_text(); rule=re.search(r'^- \*\*The gate watch \(the coordinator pass\):\*\*.*$', t, flags=re.M).group(0); p=pathlib.Path('/Users/karansai/code/stakeholder-management-rih/AGENTS.md'); s=p.read_text(); s2=re.sub(r'^- \*\*Coordinating features under a delegation \(gate watch\):\*\*.*?(?=^- Commits:)', rule+'\n', s, count=1, flags=re.M|re.S); assert s2!=s, 'rule not found'; p.write_text(s2); print('AGENTS.md: gate watch rule replaced')"
```

Then, in the first product, commit the one file on `chore/sdd-factory-setup` and run `sdd-cloud sync-base` so the cloud's base carries it. The pass itself needs the 0.3.0 image and apply (runbook section 11).
