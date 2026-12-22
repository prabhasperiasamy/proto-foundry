## Governance (added by governed-sdd preset)
### Non-negotiables
- People approve every gate (G0–G7). Agents never approve, merge or release.
- Approvals are bound to file hashes; a changed artifact needs re-approval.
- Test-first for behaviour changes; no weakening of tests to pass builds.
- Security, privacy and data-location NFRs are mandatory, not trade-offs.
- New technology, external service, permission or data flow needs an ADR and G3 approval.
- Code is written so the human developer on the pair can read and explain it.
- Principles name a gate control (`GTE-…`) from `governance/gates/gate-catalogue.yaml`; the detail lives in `governance/standards/`, not in the constitution.
### Agentic harness articles
Keep one short article of "must" rules for each of the nine harness components, each linking to its detail file in `governance/harness/`: skills, guardrails, semantic governance, context engineering, tool governance, agent orchestration, memory management, human-in-the-loop, observability and evaluation. Start from the draft in `governance/packs/constitution/constitution.draft.md`. Lists, settings and procedures stay in the detail files, not here.
### Principle register
| ID | Principle | Source (NFR / policy) | Checked by (reviewer / CI) |
|---|---|---|---|
### Amendments
Changes by pull request only; approved by tech lead and architect; semantic version bump; decision log entry; list of open features to re-check.
