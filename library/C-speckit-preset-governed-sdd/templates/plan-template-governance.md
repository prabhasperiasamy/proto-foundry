## Constitution Check — by gate control (governed-sdd)
One row per control in `governance/gates/gate-catalogue.yaml` that this feature touches. A breach needs a waiver (F13).
| Control (`GTE-…`) | Applies? | How the plan meets it | Evidence |
|---|---|---|---|
## Requirement-to-design map
| FR / NFR ID | Plan section / component | Verification (D05 / D07 ref) |
|---|---|---|
## Architecture views
Context, container and (where needed) component diagrams, as Mermaid text (template D10). Use glossary terms and catalogue IDs.
## Integration decisions
Every backend is reached through its connector, or by a direct call where NFR-INT-06 allows one.
| Touchpoint | Target (`SYS-…`) | Connector (`CON-…`) | Pattern (direct / BFF + connector) | Matrix row that decided it (IA-01) | Mock exists? | Sandbox (or none) | Contract file | Sequence diagram |
|---|---|---|---|---|---|---|---|---|

### Direct calls (NFR-INT-06)
List every call the web app makes itself. Each must meet all four conditions and be in the Graph permission register.
| Call | Service | Permission (delegated) | No secret needed? | No hub access rule needed on the result? | Register entry |
|---|---|---|---|---|---|
## Processing location
Every component, store, log, SaaS product and model this feature uses.
| Component | Catalogue or radar entry | Data classes | Region | In Australia? |
|---|---|---|---|---|
## Access design
How role, action, scope, sensitivity and column security are applied on each surface this feature adds (feeds D14).
## Threat model summary
Top threats, their controls and tests; link to `threat-model.md` (D04).
## Performance and reliability
| Budget or target ID | How it is met | How it is tested |
|---|---|---|

| Dependency down | What still works | What the user is told |
|---|---|---|
## Cost, run and support impact
- Cost model (D13) summary: build, run, three-year total; new licence types:
- Proposed build-or-run class per line (finance confirms):
- Support model and monitoring:
- Rollback approach:
## Decisions and waivers
| ADR / WVR ID | Summary | Status |
|---|---|---|
## Simplicity check
List every abstraction, layer, service or package this plan adds, and the requirement that needs it. Anything with no requirement is removed.
| Addition | Needed by (ID) | Simpler option considered |
|---|---|---|
## Sources used
| Path | Version | SHA-256 (12) |
|---|---|---|
