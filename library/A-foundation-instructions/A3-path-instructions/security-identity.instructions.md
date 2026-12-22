---
applyTo: "apps/web/src/**/auth/**,services/**/auth/**,services/**/access/**,services/**/security/**,**/*identity*/**,**/app-registrations/**"
---
<!-- id: A3-security-identity | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — security identity

## Purpose
Extra rules when working on files matching `apps/web/src/**/auth/**,services/**/auth/**,services/**/access/**,services/**/security/**,**/*identity*/**,**/app-registrations/**`. Adjust the glob to your repo layout.

## Rules
1. Use the identity platform named in the plan; never write custom crypto or password handling.
2. Least privilege: every new permission, role or scope is listed in the PR and in the threat model.
3. Validate all input at trust boundaries; encode all output.
4. No secrets in code, tests, logs or examples. Use the secret store named in the plan.
5. Any change here needs security-lead review (CODEOWNERS).
6. Sign-in is Entra ID through MSAL with PKCE. Every Graph scope is in `governance/standards/graph-permission-register.yaml` before use.
7. Authorisation is decided on the server for every request; see `governance/standards/security-standard.md`.

## Stop conditions
Stop and raise G01 if a task needs you to break any rule above.
