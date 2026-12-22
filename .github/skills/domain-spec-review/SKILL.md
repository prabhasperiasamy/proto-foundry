---
name: domain-spec-review
description: "Check business terms and requirement traceability against the approved baseline during specify, clarify, plan or analyze. Read-only. Use it to review a spec or plan for invented terms, missing source IDs or conflicting definitions. Do not use it to invent business policy, approve a spec or edit source artifacts."
license: Proprietary
---
<!-- id: J-skill-domain-spec-review | version: 2.5.0 | owner: product-owner | stage: specify,clarify,plan,analyze | status: draft -->
# Domain specification review

## When to use
- A feature introduces new domain terms, or two definitions conflict.
- Requirement traceability needs an independent check before G2, G3 or G4.

## Inputs
- Approved baseline (business intent, functional spec, NFR spec) listed in the baseline manifest
- `governance/harness/glossary.yaml`
- The feature's `spec.md` (and `plan.md`, `data-model.md` at plan or analyze)

## Procedure
1. Read the inputs. If one is missing or not the approved version, say so and stop.
2. Compare definitions, aliases, relationships and business rules in the spec with the glossary and the baseline.
3. Trace each affected requirement to its baseline source and to an acceptance criterion that can be tested.
4. For each NFR, note a missing measure, threshold or condition. Do not supply one.
5. At plan or analyze, check that data-model, interface and test names use the glossary `code_name`.

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Read-only. Never edit the spec, the glossary or the baseline. A review is not an approval.

## Output
- A table in your reply: `Requirement or term | Source section | Status (matched / conflict / missing) | Impact | Decision needed from`.
- Unresolved ambiguities are listed for `/speckit.clarify`.

## Stop conditions
- A term has two meanings in approved sources. Raise a conflict report (G02).

## Examples
- Good: "FS-CAP-01 uses 'contact'; glossary term is 'Stakeholder' — conflict; product owner to decide."
- Bad: rewriting the spec to use the preferred term.
