<!-- id: D07 | version: 2.7.0 | owner: qa-lead | stage: plan | status: draft -->
# Test strategy
- Levels (quality standard QP-01 to QP-09): unit; contract; simulation against the mock services, with the five fault modes; sandbox against real services; access and ring-fencing; end to end; accessibility; AI (permission, quality, injection); performance; security
- Which suite each test is in: simulated (every change, no tenant) or sandbox (nightly and each release candidate), and which results count as evidence (only sandbox for access rules, AI and report security)
- Test-first rule and naming with trace IDs
- Test data: the synthetic data pack and mock seeds only; no production data
- Coverage expectation and what is excluded
- Who signs off which level, at which gate
