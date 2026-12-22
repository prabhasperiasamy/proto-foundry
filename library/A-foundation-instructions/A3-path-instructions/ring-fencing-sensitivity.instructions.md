---
applyTo: "services/**/access/**,services/**/authorisation/**,**/*ring-fenc*/**,**/*sensitivity*/**,**/security-roles/**"
---
<!-- id: A3-ring-fencing-sensitivity | version: 2.4.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — ring-fencing and sensitivity

## Purpose
Extra rules when working on files matching `services/**/access/**,services/**/authorisation/**,**/*ring-fenc*/**,**/*sensitivity*/**,**/security-roles/**`. These files decide who can see what. The detail is in `governance/standards/data-classification-privacy-standard.md` (rules `DC-`) and the Functional Specification section 4. Adjust the glob to your repo layout at G3.

## Rules
1. One access rule applies on every surface: screens, search, documents, reports, exports, notifications and AI (DC-05).
2. Access combines role, action, scope and sensitivity. Deny by default; grant by rule (FS-ACC-01 to FS-ACC-04).
3. Scopes, sensitivity levels and restricted fields are settings supplied by the client's compliance team. Never hard-code them (FS-ACC-11).
4. A user without clearance cannot find a restricted record by any route, including a direct link, a count, a search hint or an AI answer (FS-ACC-04, FS-ACC-06).
5. Opinion fields are column-secured, and every read is logged (NFR-PRV-04).
6. Administrators and UST support have no standing access to restricted records (NFR-RF-03).
7. Every read of a restricted record, every export and every change is logged (FS-ACC-08).
8. Each rule has two tests: the grant and the refusal. Add any new surface to the ring-fencing test pack (NFR-RF-01).
9. Never weaken a rule or its test to make something work. That is a change request.

## Stop conditions
Stop and raise G01 if a task would change who can see a record or field. Any such change needs the compliance owner (agent authority matrix: Ask first).
