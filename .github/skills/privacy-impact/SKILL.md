---
name: privacy-impact
description: "Draft the privacy and automated-decision assessment for a feature. Use it whenever a spec or plan captures, scores, ranks, profiles or records opinion about a person, shows sentiment, priority, heat maps or AI suggestions about people, reads a mailbox or calendar, adds a field about a person, or sends personal information anywhere. It drafts; the compliance owner decides."
license: Proprietary
---
<!-- id: J-skill-privacy-impact | version: 2.5.0 | owner: compliance-owner | stage: specify,plan | status: draft -->
# Privacy and automated-decision assessment

## Why this matters
The hub holds opinions about named officials. Whether a law applies is not an engineering call, so the skill gathers the facts a compliance owner needs and leaves the decision to them.

## When to use
- A spec or plan involves sentiment, assessments, priority score, heat map, AI suggestions about people, calendar matching or AI capture.
- A feature adds a field about a person or a new recipient of personal information.

## Inputs
- Template `governance/templates/D12-privacy-and-adm-assessment.md`
- `governance/standards/data-classification-privacy-standard.md` (rules `DC-`)
- `governance/regulatory/obligations-register.yaml` (REG-003, REG-004)
- Non-Functional Specification section 7

## Procedure
1. List every field about a person the feature creates, reads or shows, with its data class.
2. Check each against "work-related only" and the prohibited list (DC-06, FS-DM-07).
3. Say who can see each field on each surface, and where it is logged.
4. Flag automated-decision relevance: does the feature score, rank, profile or suggest something about a person? Describe the inputs, the logic in plain words, and where a person confirms (DC-09, DC-12).
5. List every place the data goes: stores, logs, reports, AI, connectors. Note the processing location of each.
6. Check opt-in, opt-out, the user notice and the access-request procedure are updated (DC-07, DC-10, DC-11).
7. List the open questions for the compliance owner. Do not answer legal questions yourself.

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Never state that a law does or does not apply. Record the question and its owner.
- No real personal data in the assessment; describe fields, not people.

## Output
- `specs/<feature>/privacy-assessment.md` draft for the compliance owner.

## Stop conditions
- A field falls in the prohibited class, or the feature needs a disclosure outside the client.

## Examples
- Good: "Priority score: computed from five 1–5 ratings entered by the relationship owner; shown to scope members; a person sets every input."
- Bad: "No privacy impact — internal tool."
