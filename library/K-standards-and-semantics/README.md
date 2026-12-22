# K — Standards, semantics and agentic governance

The product-specific rule books that the constitution, the Spec Kit preset, the path rules, the skills and the CI checks all point to. This folder is laid out exactly as the files sit in the product repo: copy `governance/` to the repo root (`tools/install_into_repo.py` does this).

Added in v2.4.0 after stress-testing the library against *Governance, Guardrails & Harness Pack for GitHub Spec Kit v2 (DNSP)*. The gap analysis is in `00-governance/pack-alignment-review.md`.

## Why a separate folder

| Folder | Answers | Changes how often |
|---|---|---|
| `J-agentic-harness/` | How agents behave (skills, guardrails, tools, memory) | Rarely |
| `K-standards-and-semantics/` (this one) | What good looks like for **this product's** frontend, services, connectors, Microsoft 365, data stores and SaaS | Whenever the approved design changes |

The constitution stays short. It names the principle and the gate ID; the standard here holds the detail.

## What is here

| Path in the product repo | Holds |
|---|---|
| `governance/charter.md` | Who owns what, who approves what, how rules change |
| `governance/gates/gate-catalogue.yaml` | Every control (`GTE-…`): pass rule, evidence, owner, where it is enforced |
| `governance/regulatory/` | Obligations register (`REG-…`) and the decision on which energy-sector rules apply |
| `governance/standards/` | Technology radar, code readability, frontend, backend, integration, connectors, Microsoft 365 and Power Platform, API contracts, data stores and reporting, SaaS, security, data classes and privacy, quality, cost |
| `governance/semantics/` | Integration catalogue, system-of-record matrix, canonical model and mapping rules |
| `governance/agentic/` | AI-assisted development policy, agent authority matrix, agent inventory, agentic threat model, harness tooling matrix, component vetting policy |
| `governance/schemas/` | One JSON Schema per register, so structure is checked by a tool |

## Status of the content

Every file is `status: draft`. Three labels are used inside the files:

- **Baseline** — taken from the functional, non-functional, simulation or synthetic-data specification. The ID is cited.
- **Proposed** — an engineering default suggested here. A named owner confirms it at G1 or G3.
- **To confirm** — a fact only a person can supply (a licence, a legal position, a tenant setting).

Agents treat Proposed and To confirm items as open questions, never as approved requirements.

## How to use

1. Read `00-governance/pack-alignment-review.md` first. It lists conflicts between the baseline and the target architecture that people must settle before G0.
2. Copy this folder's `governance/` tree to the repo root.
3. Owners replace every `<...>` placeholder and confirm each Proposed value.
4. Approve the standards with the constitution at G1; confirm the technology radar and the path-rule globs at G3.
