## Scope coverage (governed-sdd)
| Baseline ID | Source doc @ version | Spec section | Status (in / out / deferred) |
|---|---|---|---|
## Actors and access
| Persona or role | What they do in this feature | Scope and sensitivity they need |
|---|---|---|
## Data and classification
| Entity or field (glossary term) | Data class | New or existing | About a person? |
|---|---|---|---|
## Integration touchpoints
State what is exchanged and with which system (catalogue ID). Do not say how; that is the plan.
| System (`SYS-…`) | Connector (`CON-…`) | Direction | What is exchanged | Data classes | Live in which release? |
|---|---|---|---|---|---|
## Non-functional requirements referenced
| NFR ID | Why it applies to this feature |
|---|---|
## Governance flags
Answer each. "Yes" triggers the named assessment before G3.
| Flag | Yes / No | If yes |
|---|---|---|
| Adds a surface where a record can be seen (screen, search, report, export, notification, feed, AI) | | Ring-fencing and residency assessment (D14) |
| Scores, ranks, profiles or records opinion about a person | | Privacy and automated-decision assessment (D12) |
| Uses any backend in the integration catalogue (Microsoft 365 included) | | A connector specification (D11) for each connector; its mock must exist before the connector is built |
| Needs live use of a system the catalogue marks `not_approved` | | Approval under NFR-INT-02 before it goes live. Not needed to build and test against the mock |
| The web app would call a service directly, not through the backend-for-frontend | | Must meet NFR-INT-06 and be listed in the plan |
| Sends anything to a person or system outside the organisation | | Only on a named user's action; the system sends nothing outside on its own |
| Adds an AI behaviour, source or agent | | AI approvals (NFR-AI-11, NFR-AI-12); review E09 |
| Adds a licence, service or usage charge | | Cost model (D13) |
| Touches a regulatory obligation | | List the `REG-` IDs: |
## Assumptions and proposals
| ID | Type (Assumption / Proposal) | Statement | Owner to confirm | Due |
|---|---|---|---|---|
## Sources used
| Path | Version | SHA-256 (12) |
|---|---|---|
## Gate status
G2: not approved (filled only by the approval record)
