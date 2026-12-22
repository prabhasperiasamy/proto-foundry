---
applyTo: "solutions/**,**/*.cdsproj,**/customizations.xml,**/*.msapp"
---
<!-- id: A3-power-platform-solution | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — power platform solution

## Purpose
Extra rules when working on files matching `solutions/**,**/*.cdsproj,**/customizations.xml,**/*.msapp`. Applies to the Dataverse tables, security roles, flows and Copilot Studio source the hub relies on. Dataverse is the system of record (decision D12); the hub has no model-driven app or custom pages (decision D10). Adjust the glob to your repo layout at G3.

## Rules
1. Change only solution source that is unpacked in the repo. Never edit a live environment, and never import to or export from one.
2. Environment-specific values use environment variables and connection references; no tenant IDs, URLs or credentials in solution files.
3. Table, column, relationship and security-role changes must match `data-model.md` and the access model in the spec. Anything else is a G3 change request.
4. Every new connector, custom connector or data-loss-prevention exception needs an ADR and security-lead review.
5. Keep one publisher prefix and one solution layering approach, as named in the plan.

## Stop conditions
Stop and raise G01 if a task needs you to break any rule above, or needs access to a live environment.
