---
applyTo: "infra/**,**/*.tf,**/*.bicep,deploy/**"
---
<!-- id: A3-infrastructure-iac | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — infrastructure iac

## Purpose
Extra rules when working on files matching `infra/**,**/*.tf,**/*.bicep,deploy/**`. Adjust the glob to your repo layout.

## Rules
1. Plan only. Never apply infrastructure changes from an agent session.
2. Network access closed by default; open only what the plan lists.
3. Show the cost impact of any new resource in the PR.
4. Changes here need architect and ops review.
5. Australian regions only: `australiaeast`, `australiasoutheast`, `australiacentral`, `australiacentral2` (NFR-ARC-02). The write hook and CI block any other literal region.
6. Tag every resource: owner, environment, cost centre, feature, and core or client (FO-12).
7. Identities are managed identities; secrets are key vault references. No key or password in a parameter file.

## Stop conditions
Stop and raise G01 if a task needs you to break any rule above.
