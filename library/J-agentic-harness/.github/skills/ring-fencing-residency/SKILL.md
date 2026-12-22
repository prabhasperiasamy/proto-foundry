---
name: ring-fencing-residency
description: "Check ring-fencing, sensitivity and Australian data residency for a feature. Use it whenever a spec, plan or change adds anywhere a record can be seen, sent or stored: a screen, list, search, link, document, report, export, notification, feed, AI source, connector target, log, cache, region or hosting choice. Read-only; it drafts the assessment for the compliance owner."
license: Proprietary
---
<!-- id: J-skill-ring-fencing-residency | version: 2.5.0 | owner: compliance-owner | stage: specify,plan,implement | status: draft -->
# Ring-fencing and data residency check

## Why this matters
Ring-fencing fails at the edges: a count, a search hint, an export, an AI answer. Walking every surface on purpose is the only way to find the one nobody thought of.

## When to use
- A spec or plan adds anywhere a record can be seen, sent or stored.
- Before G3 and before G5 on data-access changes.

## Inputs
- Template `governance/templates/D14-ring-fencing-and-residency-assessment.md`
- Functional Specification section 4; Non-Functional Specification sections 6 and 8
- `governance/standards/data-classification-privacy-standard.md`
- `governance/semantics/integration-catalogue.yaml`
- `governance/standards/technology-radar.yaml` (allowed regions)

## Procedure
1. List every surface the feature touches: screen, list, search, direct link, document, report, export, notification, feed, AI answer.
2. For each surface, state how role, action, scope and sensitivity are applied, and which test proves the refusal.
3. Check counts, hints and error messages do not reveal that a hidden record exists.
4. Check administrators and support staff get no standing access through the new path (NFR-RF-03).
5. List every component, store, log, SaaS product and model the data reaches, with its processing location from the catalogue or radar.
6. Flag any location that is missing, outside Australia or marked to confirm.
7. Confirm the access log and the "who saw what" report cover the new records (NFR-RF-05).
8. Record each gap as a finding with the requirement ID. Do not propose weakening a rule.

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Read-only. Never change a rule, a setting or a test.
- Never state that an obligation is met; report the evidence and let a person decide.

## Output
- A draft D14 assessment with findings, for the compliance owner.

## Stop conditions
- A processing location is unknown, or a surface has no refusal test.

## Examples
- Good: "Feed preview shows interaction subject for records in the user's scope; refusal test: `fs_acc_03_feed_hides_other_scope`."
- Bad: "Ring-fencing handled by Dataverse."
