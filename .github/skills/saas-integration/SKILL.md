---
name: saas-integration
description: "Assess or build an integration with any third-party SaaS product. Use it whenever a task names a vendor product or external service, an API key, a vendor SDK, a webhook from outside, or asks 'can we connect to X'. Covers the approvals needed first, data residency and sub-processor checks, backend-only access, webhook verification, vendor limits, cost tiers and the exit plan."
license: Proprietary
---
<!-- id: J-skill-saas-integration | version: 2.7.0 | owner: architect | stage: plan,implement | status: draft -->
# SaaS integration

## Why this matters
A SaaS product is someone else's computer in a region you have to check. Approval, residency and what data classes may be sent are decided by people before any code exists, because sent data cannot be recalled.

## When to use
- A plan names a third-party SaaS product.
- A task touches a SaaS connector.

## Inputs
- `governance/standards/saas-integration-standard.md` (rules `SAAS-`)
- `governance/semantics/integration-catalogue.yaml`
- `governance/standards/licence-consumption-register.yaml`
- The vendor's published API and data-location documentation (on the allow list)

## Procedure
1. Check the catalogue entry. The generic SaaS connector (CON-23) is built and tested against its mock. A real product needs its own entry with an approval record and a residency record before it is connected in sandbox or live mode: without them, build against the mock and draft the request (SAAS-01, SAAS-02).
2. List the data classes the feature would send. Remove anything the entry does not allow (SAAS-03).
3. Check whether the product trains on or applies AI to the data; if so it is an AI service (SAAS-04).
4. Design backend-for-frontend plus connector; follow the `connector-development` skill (SAAS-05, SAAS-06).
5. Design inbound webhooks: verify, queue, make replays harmless (SAAS-08).
6. Record the API tier, limits and expected volumes for the cost model (SAAS-11).
7. Write the degradation row and the exit-plan test (SAAS-10, SAAS-13).

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- The browser never calls a SaaS product.
- Vendor facts come from the vendor's current documentation, cited, never from memory.

## Output
- A draft catalogue entry and approval request, or the connector work for an approved product.

## Stop conditions
- A task needs a real product that is not approved, a product that hosts data outside Australia, or a key in the browser.

## Examples
- Good: A draft catalogue entry listing region, sub-processors and allowed data classes, handed to the architect.
- Bad: Adding a vendor SDK to `apps/web` to save a round trip.
