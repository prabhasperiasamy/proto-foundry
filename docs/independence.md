# The engine knows no product

The principle, and the plan that applies it (owner, 24 December 2026: "apply these changes carefully").
The engine is a tool for building products under governed, spec-driven development with two human gates
per feature. The first product it built taught it most of what it knows (`docs/lessons.md`); none of that
product's facts belong in it.

## What "independent" means here

1. Nothing in the engine's code, settings, templates or tests names the first product, its client, its
   domain terms or its variables. A test holds this: `tests/test_sdd_init.py`,
   `test_nothing_in_the_new_product_names_the_first_product`, lists the exceptions and why.
2. A new product starts from the engine alone: `sdd-engine init` writes everything a product needs before
   its first commit, and `sdd-cloud onboard` prints what a person does to put it in the cloud.
3. The engine proves itself without a product: its own tests, run on every change (`pipeline/proposed/engine-ci.yml`).
4. The first product is a consumer like any other: it installs a pinned version, and anything it needs
   from the engine arrives as an engine release.

## The plan, step by step

| Step | What | State (24 Dec 2026) |
|---|---|---|
| 1 | Inventory of first-product residue and of tests that read the root as a product | done |
| 2 | The sample product Fieldnotes replaces the first product's settings at the root | done (8b8eb47) |
| 3 | `sdd-engine init`: a new product in one command, with neutral AGENTS, constitution, delegation record and policy templates | done (554a3ee) |
| 4 | One installer: the library's installed documents placed by `init`; the library's own installer stays for the library's tests | done, inside step 3 |
| 5 | `sdd-cloud onboard`: the owner's cloud steps from the product's settings; `docs/onboarding.md` | done (6c21c6a) |
| 6 | `docs/lessons.md`; this plan; `tools/sdd_amend_constitution.py` (the G1 record in the same commit) | this commit |
| 7 | Engine CI draft under `pipeline/proposed/engine-ci.yml` (a person installs it: `.github/` is human-owned) | this branch |
| 8 | The coordinator into the cloud: proposal and ADR, owner decides | ADR-ENGINE-02 accepted 24 Dec 2026; feature ENG-01 built the same day on `engine/eng-01-coordinator-pass` (`docs/features/ENG-01-coordinator-pass/`); the 0.3.0 release, the image and apply, and one observed pass are the owner's |
| 9 | Full cloud suite, version 0.2.0, the owner's merge and tag | done: v0.2.0, v0.2.1, v0.2.2 released 24 Dec 2026 |

## Residue decisions

Where the first product's text still stands and why:

- **Domain packs.** The library's skills, agents, instructions, prompts, standards, semantics, regulatory
  overlay, presets and evaluation cases are the first product's domain: a government-stakeholder hub on
  Microsoft 365 in Australia. They are useful to a product like it and noise to any other. **Proposal:**
  split the library into a core (the driver's governance: constitution and AGENTS templates, gates, the
  hooks, the gate check, the generic standards such as readable code and security) and domain packs, each
  a folder a product chooses at `init` (`--domain-pack stakeholder-m365-au`). Until then the residue test
  lists these paths as allowed and `init` places them all.
- **Three protected names.** `.spectral.yaml`, `.gitleaks.toml` and `governance/charter.md` in the library
  carry the first product's rule names, domains and one sentence. The hook refuses an agent's write to
  those names anywhere; the neutral copies are staged under `tools/sdd_init_templates/library-neutral/` and
  `docs/owner-steps.md` step 4 is the owner's `cp`. The residue test names them `pending_owner_sync`.
- **The cloud module's history.** `tools/sdd-cloud/docs/` (spec, plan, tasks, runbook) cites the first
  product's paths and decisions as history. It is not rewritten; the README says what it is.
- **The image.** Until 0.2.1 the Dockerfile copied the building product's `package.json` and lock, so the
  image could only be built from a product and carried that product's Playwright pin. Since 0.2.2 the engine
  root's sample package files feed it and `image build --tfvars` builds from the engine; `image_extra_tools`,
  read and never acted on, is retired. Decision for the owner when a second product arrives: one Playwright
  version per foundry, pinned in the engine, products follow it.
- **The Australian region.** `sdd_cloud/config.py` refuses a region outside Australia, which was the first
  product's contract. **Follow-up:** an `allowed_regions` setting whose sample value is Australia, so a
  product's residency rule is its own setting and the check stays.

## What a new product still needs from a person

In order, as `init` prints them: the first commit; the baseline folder and its G0 record; the constitution
stage (`sdd run C-0`, decided by a person); the cloud onboarding (`sdd-cloud onboard`); the first feature's
start gate. The engine cannot do these: each is a decision the constitution reserves to people.
