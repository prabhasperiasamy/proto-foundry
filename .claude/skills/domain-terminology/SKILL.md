---
name: domain-terminology
description: "Apply the approved business terms from the glossary when writing or reviewing specs, plans, data models, API contracts, code names, test names or UI text. Use it whenever a business noun appears: stakeholder, organisation, interaction, commitment, position, risk, role, scope, sensitivity or any term that might have a synonym."
license: Proprietary
---
<!-- id: J-skill-domain-terminology | version: 2.5.0 | owner: product-owner | stage: specify,plan,implement | status: draft -->
# Domain terminology

## When to use
- Writing or reviewing `spec.md`, `plan.md`, `data-model.md`, API contracts or UI text.

## Inputs
- `governance/harness/glossary.yaml`

## Procedure
1. Load the glossary.
2. For each business noun in the draft, find the approved term. Replace any `avoid` synonyms with it.
3. Use the term's `code_name` for entities, fields and endpoints.
4. Use enumeration values exactly as listed.
5. For a term that isn't in the glossary, add it to a "Proposed terms" table in the draft. Don't edit the glossary.

## Rules
- Never change a definition. Never use a `proposed` term as if it were approved.

## Output
- The updated draft and a "Terms used" table (term, status).

## Stop conditions
- A source uses one term with two meanings. Raise a conflict report (G02).
