<!-- id: D04 | version: 2.7.0 | owner: security-lead | stage: plan | status: draft -->
# Threat model — `specs/<NNN>/threat-model.md`
## Scope and data flows
Components, trust boundaries, data classes (from D06), external services.
## Security threats (STRIDE per element)
Cover the web app, the backend-for-frontend, the background service, each connector, each direct call and each inbound entry point such as a webhook, as well as the AI assistant, capture and admin access (NFR-SEC-S03).
| ID | Element | Threat | Likelihood | Impact | Control | Test / evidence | Owner |
|---|---|---|---|---|---|---|---|
## Privacy threats (LINDDUN per flow of personal or opinion data)
| ID | Flow | Threat (linking, identifying, non-repudiation, detecting, data disclosure, unawareness, non-compliance) | Control | Test / evidence | Owner |
|---|---|---|---|---|---|
## Connector and mock threats
Credential theft; a scope wider than needed; a data class sent to a target not approved for it; a replayed webhook; a connector set to live by mistake; a mock that accepts a real token or ships with the product.
## AI-specific threats (if the product uses AI)
Prompt injection, data leakage through model, over-broad tool permissions, unsafe output, model or cost abuse.
## Residual risk
Accepted by: (security lead, at G3)
