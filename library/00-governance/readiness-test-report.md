<!-- id: 00-readiness-test | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->
# Readiness test report — 30 Nov 2026

## Purpose
Record the end-to-end sanity and regression test of this library and the four product specifications: what was run, what it found, what was fixed, and what is still not proven. A person deciding whether to start `/speckit.constitution` reads this first.

## Result
- **Regression: 48 checks, 48 passed.** Re-run it with `python3 tools/run_regression.py --specs ../specs --tools ../.tools`.
- **Audit: three independent reviews raised 109 findings.** Each was fixed, or recorded as an open decision for a person (section 6) or as a known limit (section 5); one finding was wrong and dropped. The fixes are library v2.7.0 and specification versions FS v1.5, NFR v1.5, SIM v1.5 and SYN v1.3. The fixes were not re-audited by a second independent review.
- **Ready to start:** the guidance, the gates, the local guardrail hooks and the checks that ship here.
- **Not yet proven:** anything that needs GitHub, Copilot, a tenant or product code. Section 5 lists each item. Read it before relying on a control.
- Every asset is still `status: draft`, and the four specifications are drafts. Nothing here is approved until its named owner approves it.

## 1. What the regression runs

| Group | Checks | What it proves |
|---|---|---|
| 1. Library | 8 | Inventory matches the manifest; every JSON, YAML and Python file parses; all 59 template types and 6 enforcement items are present; registry paths and eval links resolve; 30 hook unit tests pass; no wording survives from a superseded decision |
| 2. Install | 7 | The library installs into an empty repository; the skill, register, residency and Graph-scope checks and the hook tests pass in the installed layout; every governance path an installed file cites exists |
| 3. Gates | 13 | A feature is walked from G0 to G4: each gate fails with no approval, fails for an agent account, passes for a person, and goes stale when the approved file changes; traceability fails for a requirement with no task |
| 4. Spec Kit | 7 | `specify` 0.12.11 initialises a project; the preset and the gate extension install; four commands hold both the governance text and the core steps |
| 5. Specifications | 7 | The latest four versions name each other; every cited requirement ID is defined; no broken table or duplicate ID; the integration catalogue matches the 26 connectors; every connector has test scenarios and synthetic data; the library cites the current versions |
| 6. Tools | 6 | Conftest (7 policy tests), actionlint, zizmor, yamllint, check-jsonschema (7 registers) and Gitleaks accept the configs |

Also run by hand in this test: Spectral and dependency-cruiser against small sample inputs (both behaved as designed).

## 2. Coverage of the overarching requirement

| Requirement | Specifications | Library |
|---|---|---|
| Custom React and TypeScript frontend, CRM style | FS D10, NFR-ARC-03 | `frontend-standard.md`; path rules `frontend-react-typescript`, `frontend-accessibility`; skill `frontend-react-typescript` |
| Light social-media theme | FS 6.20 (FS-SOC-01 to 06), screen S21 | Frontend standard and skill (feed, follow, mention patterns) |
| Backend: custom services, Microsoft 365, cloud, SaaS, warehouse, databases, reporting | FS D12, D14, D18; NFR-ARC, NFR-INT | Standards for backend services, Microsoft 365 and Power Platform, data stores and reporting, SaaS; matching path rules and skills |
| Direct API calls and calls through connectors | FS D14, NFR-INT-06 | `integration-architecture-standard.md`; dependency-cruiser rule that keeps vendor SDKs in connectors, with a named exception for direct calls |
| A real connector for every backend (26) | SIM 3.2 (CON-01 to CON-26), D15, D16 | `integration-catalogue.yaml` (26 entries, schema-checked); `connector-framework-standard.md`; skill `connector-development`; template D11; review E12; gate controls GTE-INT-01 to 06 |
| Mock services for development and integration testing, Microsoft 365 included | SIM 5.1 to 5.18, D17; SYN seeds | Skill `mock-service-development`; template D15; path rule `simulation-synthetic-data`; skill `contract-testing-simulation` |
| Simulated, sandbox and live modes | SIM S1 | Hooks block a connector set to live and any tenant sign-in by an agent |
| Local AI tools (Copilot, custom agents) | SIM CON-18, FS-ASK-05 and 06 | Catalogue SYS-018; in-product AI path rule; review E09 |
| Hosted on Azure, in Australia | FS D11, NFR-ARC-01 and 02, NFR-AI-01 | `azure-hosting-standard.md`; `guard_content.py`, `check_residency.py`, `residency.rego`; path rule `infrastructure-iac`; skill `ring-fencing-residency` |
| Entra ID sign-in; roles through the client's Microsoft 365 E5 or E7 features | NFR-SEC-A01 to A13, FS O22 | `security-standard.md`; path rule `security-identity`; Graph permission register and `check_graph_scopes.py` |
| Architecture, coding and security practice; security guardrails | NFR-SEC, NFR-ARC | Fourteen standards; guardrail hooks; reviews E02, E03, E06, E13 |
| Performance benchmarks | NFR-PRF | `quality-performance-observability-standard.md`; skill `performance-testing`; review E04; template D05 |
| Cost guards (capex and opex) | NFR-LIC-01 to 04 | `finops-cost-standard.md`; licence register; skill `cost-estimation`; template D13; review E14 |
| Architecture documents, conceptual and sequence diagrams, security reviews | — | Templates D03, D04, D10, D12, D14; skills `architecture-artefacts`, `threat-modeling`, `privacy-impact` |
| Skills, semantic governance and harness files that feed Spec Kit | — | Folder J (constitution draft, 19 skills, glossary, context, tool and memory policies); folder K; preset in folder C; extension in folder H |
| Human-readable code for pair development | FS D13 | `code-readability-standard.md`; path rule and skill `readable-code`; gate control GTE-READ-01; Definition of Done in the charter |
| Client limits: records in Dataverse, documents in SharePoint; same access rules everywhere; AI links to sources; human approval; nothing leaves on its own | FS D12, D19, D20; NFR-INT-13; SIM IT-127 | System-of-record matrix; path rule `ring-fencing-sensitivity`; reviews E09 and E13; gates G0 to G7 |
| Out of scope: customer CRM, media tools, external portals | FS scope section | Catalogue marks these connectors as built against a mock with no live release |

## 3. What the audit found and fixed

| Area | Findings | Examples of what changed |
|---|---|---|
| Four specifications | 34 | Background service, service-identity exceptions and "nothing leaves on its own" made explicit (D18 to D20, NFR-INT-13, IT-127); social features given requirements; local-AI connector moved to wave 1; Azure budgets and E5/E7 role management added; folder names aligned with the library |
| Guidance (folders 00, A, B, C, E, G, I) | 47 | Path-rule globs matched to the real layout; connector, mock and direct-call columns added to templates and overlays; reviews given the connector and mock inputs; 11 eval cases added (65 in all) |
| Harness and enforcement (folders D, F, H, J, K, tools) | 28 groups | One shared list of protected paths for hooks and CI; shell guard rewritten to parse commands; content guard covers region display names and cross-region AI deployments; residency and Graph-scope checks rewritten; gate check validates changed approval records; CI actions and images pinned; Azure hosting standard, mock-service skill and template D15 added; gate catalogue gained connector controls and an honest enforcement status |

Defects found by this test run itself and fixed: a corrupted header in `technology-radar.yaml` (duplicate key), one broken table row in SIM v1.5, and two test strings in `test_hooks.py` that the secret scanner flagged.

## 4. Enforcement status of the 27 gate controls
From `governance/gates/gate-catalogue.yaml`: **5 working, 9 partly, 8 review only, 5 not built.** A control marked "partly", "review only" or "not built" depends on a person until the missing check exists.

## 5. What is not proven

| # | Limit | Why it matters | Who closes it |
|---|---|---|---|
| 1 | The two CI workflows pass lint and security audit but have never run on GitHub | A workflow can lint clean and still fail on a real pull request | Tech lead, on the first pull request |
| 2 | Branch rules and required code-owner review are a checklist, not a setting this library can apply | Without them, CODEOWNERS and the gate job can be bypassed | Repository admin |
| 3 | The Copilot hook was written from GitHub's reference and unit-tested with crafted payloads; never run inside Copilot | Copilot users may have no hook protection until this is tried | Tech lead |
| 4 | The shell guard cannot see a write made by a script the agent runs (for example `python -c`) | A determined or misled agent could still change a protected file locally; CI and code owners are the backstop | Accepted limit; keep limits 1 and 2 closed |
| 5 | The MCP allow list, the network allow list and per-role edit paths are advisory | Stated in the files; nothing blocks a breach | Platform team, security lead |
| 6 | The 65 eval cases and 20 skill test cases have not been run against an agent, apart from a two-case pilot of `readable-code` (9 of 9 assertions with the skill, 6 of 9 without, one run each) | The prompts are reviewed, not measured | QA lead |
| 7 | Spectral, dependency-cruiser, Conftest and Gitleaks were run on sample inputs only; there is no product code yet | Rules may need tuning on the first real contract and module | Tech lead |
| 8 | CI jobs for lint, type check, unit tests, code scanning, accessibility, performance and the simulated suite are not built | These need the product's own code and toolchain | Tech lead, during the first feature |
| 9 | dependency-cruiser does not read TypeScript 7 (it reports zero modules) | CI fails on zero modules so this cannot pass silently; pin TypeScript 6 or wait for support | Tech lead |
| 10 | Nothing was tested against a tenant, a sandbox or a real backend | By design at this stage; evidence for access rules, AI and report security comes only from real services (NFR-INT-11) | Test lead, in sandbox mode |

## 6. Open decisions in the specifications
These are recorded as open items, not settled by this test:
1. The move from the model-driven Power App to a custom web app (D10) awaits client approval.
2. Auto mode against "a person approves before anything is used" (FS O21).
3. Which E5 or E7 features the client has and will use for role management (FS O22).
4. 39 or 45 simulated Evoenergy accounts (SIM Q18, SYN D14).
5. An inconsistent example email beat, and re-basing dates against the mid-2025 restructure (SYN D15, D16).

## Stop conditions
The regression fails, or a limit in section 5 is relied on as if it were closed.
