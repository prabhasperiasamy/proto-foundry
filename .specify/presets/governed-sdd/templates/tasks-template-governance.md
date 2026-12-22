## Traceability (governed-sdd)
Every task line uses: `- [ ] T### [P?] [FR-###, AC-###] Description — path/to/file`
## Coverage
| FR / NFR ID | Tasks | Test tasks |
|---|---|---|
## Required task types
Include each type the feature needs; say "not applicable" with a reason for any left out. Test tasks come before the build tasks they prove.
- [ ] Contract files and contract tests (before any code against the interface)
- [ ] Unit tests, then the code
- [ ] Access tests: the grant **and** the refusal for each rule; add new surfaces to the ring-fencing test pack
- [ ] Mock service and its seed data, for any backend whose mock does not exist yet (before the connector; in `mocks/`, never mixed with connector code)
- [ ] Connector work in simulated mode: specification (D11), mapping, contract tests, the five fault-mode tests, the data class filter test
- [ ] A note of what must still be run in sandbox mode by a person (parity, and any evidence for access rules, AI or report security)
- [ ] Accessibility checks for each new screen
- [ ] Observability: correlation ID, logs, metrics, alerts
- [ ] Security: threat-model controls and their tests; scans
- [ ] Residency check for any new component or region
- [ ] Performance test for each budget the plan names
- [ ] Infrastructure code (plan only; a person applies)
- [ ] Documents and diagrams: architecture document, sequence diagrams, ADRs, connector specification
## Mandatory closing tasks
- [ ] NFR verification per D05
- [ ] Security scan and threat-model checks per D04
- [ ] Run book, monitoring and rollback steps
- [ ] Docs and release notes draft
- [ ] "How to read this change" note for each pull request (code readability standard, RD-29)
