<!-- id: J-Art3 | version: 2.4.0 | owner: product-owner | stage: all | status: draft -->
# Art. 3 — Semantic governance

## Purpose
Make sure people, specs, code and AI use the same words with the same meaning.

## What is governed
- **Terms and definitions:** `glossary.yaml`.
- **Entities and relationships (simple ontology):** the `relations` field in `glossary.yaml`.
- **Code names:** each term has an approved code name used in data models, APIs and variables.
- **Units, formats and enumerations:** dates, currency, status values.
- **Systems and ownership of data:** `governance/semantics/integration-catalogue.yaml` and `system-of-record-matrix.yaml`.
- **Shared data model and field mapping:** `governance/semantics/canonical-model-and-mapping.md`. Every field carries a data class.
- **Interpretation decisions:** how a disputed term or rule was settled, in `glossary.yaml` under `interpretation_decisions`.

## Rules
1. The product owner owns meanings. The agent never does.
2. Specs use glossary terms exactly. Synonyms are listed as `avoid` and are flagged in review.
3. A new term is added to `glossary.yaml` with status `proposed`. It can be used in an approved spec only once the owner marks it `approved`.
4. Changing a definition is a change request (F14). Affected specs, data mappings and tests are listed in the request.
5. A database field name or a model-suggested synonym never overrides the approved business meaning.
6. AI features in the product use the glossary for their prompts and answers.
7. If a source uses a term in two ways, the agent raises a conflict report (G02) and does not choose.

## By stage
| Stage | What happens |
|---|---|
| Specify, clarify | List candidate terms; surface conflicting definitions (skill `domain-spec-review`) |
| Plan, analyze | Map terms to data-model, interface and test names; flag unmapped terms and unclear aliases |
| Implement | Use `code_name` and enumeration values exactly (skill `domain-terminology`) |

## Checks
- Spec review (E01) flags terms that aren't in the glossary.
- Optional CI: search specs for `avoid` synonyms.

## Stop conditions
A term is missing, unclear or used two ways and the answer changes scope, data or a test.
