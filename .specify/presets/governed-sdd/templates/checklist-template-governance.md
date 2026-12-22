## Requirement quality items (governed-sdd)
Each item: `- [ ] CHK### [ID] Is <requirement> complete / clear / measurable / consistent / traceable?`
Severity of any failed item: Critical / High / Medium / Low.
## Checklist families
Generate one checklist per family the feature touches. Checklists are owned by the reviewer named; the builder never ticks them.
| Family | Owner | Standard to test the requirements against |
|---|---|---|
| Security | Security lead | `security-standard.md` |
| Privacy and automated decisions | Compliance owner | `data-classification-privacy-standard.md` |
| Ring-fencing and residency | Compliance owner | Functional Specification section 4; NFR sections 2 and 6 (and 8 for AI processing location) |
| Integration and connectors | Architect | `integration-architecture-standard.md`, `connector-framework-standard.md`, `m365-power-platform-guardrails.md` |
| Performance and reliability | QA lead | `quality-performance-observability-standard.md` |
| Accessibility | QA lead | NFR section 10 |
| Cost | Cost owner | `finops-cost-standard.md` |
| Architecture and glossary consistency | Architect, product owner | `technology-radar.yaml`, `glossary.yaml` |
