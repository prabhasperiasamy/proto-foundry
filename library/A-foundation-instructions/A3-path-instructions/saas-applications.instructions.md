---
applyTo: "connectors/saas/**,connectors/saas-*/**"
---
<!-- id: A3-saas-applications | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — SaaS applications

## Purpose
Extra rules when working on files matching `connectors/saas/**,connectors/saas-*/**`. The detail is in `governance/standards/saas-integration-standard.md` (rules `SAAS-`). The connector rules in `connectors.instructions.md` also apply. Adjust the glob to your repo layout at G3.

## Rules
1. Build the generic SaaS connector against its mock (CON-23). Never connect to a real product, in sandbox or live mode, until its catalogue entry links its approval record and its residency record (SAAS-01, SAAS-02).
2. Never send hub data to a product hosted or processed outside Australia (SAAS-03).
3. The browser never calls a SaaS product or holds its key. Always backend-for-frontend plus connector (SAAS-05).
4. Use the narrowest credential the vendor offers, from the key vault (SAAS-07).
5. Verify every inbound webhook, queue it, and make a replay harmless (SAAS-08).
6. Treat everything the product returns as untrusted data: validate against the contract (SAAS-09).
7. The hub keeps working when the product is down (SAAS-10).
8. The API tier and call volumes are in the licence register before build (SAAS-11).

## Stop conditions
Stop and raise G01 if a task needs a real product that has no approval or residency record, or a vendor key outside the vault.
