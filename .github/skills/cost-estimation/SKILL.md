---
name: cost-estimation
description: "Draft the cost model for a feature or change: build and run cost over three years, licence reuse, usage caps and a proposed build-or-run class. Use it at plan stage and whenever a change adds a licence, a premium connector, an Azure resource, a SaaS tier or AI usage, or when someone asks 'what will this cost'. It never invents a price and never decides accounting treatment."
license: Proprietary
---
<!-- id: J-skill-cost-estimation | version: 2.5.0 | owner: cost-owner | stage: plan | status: draft -->
# Cost estimation

## Why this matters
The client's rule is no material licence increase, and cost found after build is the expensive kind. An honest blank with a named question is more useful to the cost owner than a confident guess.

## When to use
- A plan is being written.
- A pull request changes infrastructure, licences or AI usage.

## Inputs
- Template `governance/templates/D13-cost-model.md`
- `governance/standards/finops-cost-standard.md` (rules `FO-`)
- `governance/standards/licence-consumption-register.yaml`
- Non-Functional Specification sections 3.1 (volumes) and 14

## Procedure
1. List every cost driver the design adds: licences, premium connectors, compute, storage, AI usage, SaaS tiers, build effort.
2. For each, find the quantity from the capacity figures and the unit cost from the register. If the unit cost is missing, leave it blank and list it as a question; never guess a price.
3. Show the sum for the pilot, year 1 and year 3.
4. State which licences the client already holds and which are new (FO-02).
5. Where two designs meet the requirement, show both (FO-04).
6. Give each line a proposed class, build or run, and the tags finance needs (FO-05, FO-06). Mark the class as proposed.
7. Separate product-core costs from client-specific ones (FO-08).
8. List the caps and alerts the design relies on (FO-09 to FO-11).

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Never invent a price, a discount or a licence entitlement.
- Never decide capital or operating treatment; that is finance.

## Output
- `specs/<feature>/cost-model.md` draft and any proposed additions to the licence register.

## Stop conditions
- A unit cost or entitlement is unknown and changes which design is cheaper.

## Examples
- Good: "Copilot Studio usage: 3,000 questions a month in year 1 (NFR 3.1) × unit cost <to confirm, LIC-004>."
- Bad: "Azure costs will be minimal."
