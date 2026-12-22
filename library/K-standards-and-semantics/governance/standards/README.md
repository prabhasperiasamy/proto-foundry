# Standards library

The detail behind the constitution's principles. Each standard has short, numbered rules so a spec, a plan, a review finding or a test can cite one rule.

## Index

| Standard | Rule prefix | Owner | Read at |
|---|---|---|---|
| `technology-radar.yaml` | — | Architect | plan, implement |
| `code-readability-standard.md` | `RD-` | Tech lead | implement, code review |
| `frontend-standard.md` | `FE-` | Tech lead | plan, implement |
| `backend-service-standard.md` | `BE-` | Tech lead | plan, implement |
| `integration-architecture-standard.md` | `IA-` | Architect | plan |
| `connector-framework-standard.md` | `CF-` | Architect | plan, implement |
| `m365-power-platform-guardrails.md`, `graph-permission-register.yaml` | `MS-` | Architect, security lead | plan, implement |
| `api-contract-standard.md` | `API-` | Architect | plan, implement |
| `data-stores-warehouse-reporting-standard.md` | `DS-` | Architect | plan, implement |
| `saas-integration-standard.md` | `SAAS-` | Architect | plan |
| `security-standard.md` | `SC-` | Security lead | plan, implement, review |
| `data-classification-privacy-standard.md` | `DC-` | Privacy / compliance owner | specify, plan, implement |
| `quality-performance-observability-standard.md` | `QP-` | QA lead | plan, implement, converge |
| `finops-cost-standard.md`, `licence-consumption-register.yaml` | `FO-` | Cost owner | plan, G5 |
| `azure-hosting-standard.md` | `AZ-` | Architect | plan, implement |

## Proposed repository layout

The path rules in `.github/instructions/` use these folders. Confirm or change them at G3, then update the globs.

```text
apps/web/            React and TypeScript single-page app
services/<name>/     Backend services, including the backend-for-frontend (bff)
connectors/<name>/   One folder per external system; same interface for all
packages/<name>/     Shared code: canonical model, design tokens, test helpers
contracts/           OpenAPI and AsyncAPI files shared across features
solutions/           Power Platform solution source (Dataverse, flows, Copilot Studio)
reporting/           Power BI projects and theme
warehouse/           Warehouse models and load jobs
infra/               Infrastructure as code (Bicep)
mocks/               Mock services, one per backend, and their fixtures (never deployed to a client)
data/synthetic/      Synthetic data packs and mock seeds (never real data)
scenarios/           Scenario files for the scenario engine
proxy/               Settings for the local proxy that injects faults into direct calls
tests/               Cross-cutting tests: end to end, load, ring-fencing, AI
environments/        Settings per environment, including each connector's mode (human-owned)
tenant/, pipeline/   Tenant set-up scripts and the delivery pipeline (changed only with a person)
docs/architecture/   System-level architecture document and diagrams
docs/adr/            Architecture decision records
```

## Rules for the standards themselves
1. A standard never relaxes the constitution or the approved baseline. If it conflicts, the baseline wins and the conflict is reported (prompt G02).
2. A rule marked **Proposed** is a suggestion until its owner confirms it. Agents list it as a proposal in the plan.
3. A rule an agent must never break has an enforced control in `governance/gates/gate-catalogue.yaml`. A rule with no control is advisory and says so.
4. Detail that changes with each feature belongs in that feature's `plan.md`, not here.
