<!-- id: K-std-quality | version: 2.7.0 | owner: qa-lead | stage: plan,implement,converge | status: draft -->
# Quality, performance and observability standard

## Purpose
The test layers every feature needs, the performance budgets it must meet, how it behaves when something is down, and what it must emit so a fault can be traced.

Baseline targets live in the Non-Functional Specification and are cited by ID; they are not repeated as new numbers here. Other rules are **Proposed**.

## Rules

### Test layers
| ID | Layer | What it proves | Runs |
|---|---|---|---|
| QP-01 | Unit | One rule or function, no network | Every commit |
| QP-02 | Contract | Provider and consumer both honour the contract (API-13) | Every pull request |
| QP-03 | Simulation | The flow works against the mock services, with no tenant, including the five fault modes (CF-14) | Every change (the simulated suite) |
| QP-04 | Access and ring-fencing | Each role, scope, sensitivity level and column profile, on every surface: zero failures (NFR-RF-01) | Every pull request that touches data access; full pack every release |
| QP-05 | End to end | Each acceptance criterion, through the browser | Every pull request for the feature; full set nightly |
| QP-06 | Accessibility | Automated checks on every screen; manual keyboard and screen-reader pass (NFR-UX-01, NFR-UX-05) | Automated per pull request; manual per release |
| QP-07 | AI | Permission pack, quality set and injection set (NFR-AI-05, NFR-AI-07, NFR-AI-08) | Every release and every change to prompts or sources |
| QP-08 | Performance | Section 3 targets at 200 users and year-3 volumes (NFR-PERF-01, NFR-PERF-09) | Before each release |
| QP-08a | Sandbox | The same connector and access scenarios against real services in the UST tenant; the only accepted evidence for access rules, AI behaviour and report security (NFR-INT-11) | Nightly and each release candidate, run by a person or the pipeline |
| QP-09 | Security | Scans on every pull request; independent penetration test per release (NFR-SEC-S04) | As stated |

Every test names the requirement ID it proves. A test is never weakened, skipped or deleted to get a pass (guardrail GR-B6).

### Coverage
| ID | Rule |
|---|---|
| QP-10 | Every requirement ID has at least one test (GTE-SPEC-02). Every access rule has a test for the refusal as well as the grant. |
| QP-11 | **Proposed** line coverage floor for custom code: `<set at G3>`. Coverage is a floor, not a goal: a meaningful test beats a covered line. |

### Performance budgets
| ID | Budget | Source |
|---|---|---|
| QP-12 | Standard pages within 3 s for 95% of requests | NFR-PERF-02 |
| QP-13 | Record search within 5 s for 95% of queries | NFR-PERF-03 |
| QP-14 | Dashboards within 10 s with security applied | NFR-PERF-04 |
| QP-15 | Plain-English answer within 30 s (90%); briefing pack within 2 minutes (90%) | NFR-PERF-05, NFR-PERF-06 |
| QP-16 | API response time at the 95th percentile: `<set at G3 so that QP-12 holds>` | Proposed |
| QP-17 | Frontend lab budgets in FE-32 and FE-33 | Proposed |
| QP-18 | Connector freshness: each catalogue entry states how old its data may be | Proposed |
| QP-19 | Platform request limits with 50% headroom at peak | NFR-PERF-10 |

A plan states which budgets the feature touches and how each is tested (template D05).

### Reliability and graceful degradation
| ID | Rule |
|---|---|
| QP-20 | Availability, recovery time and recovery point follow NFR-AVL-01, NFR-AVL-04 and NFR-AVL-05. Disaster recovery stays inside Australia (NFR-AVL-09). |
| QP-21 | The plan has a degradation table: for each dependency, what the user can still do when it is down and what they are told. AI down: manual entry, search and dashboards continue (NFR-AVL-10). |
| QP-22 | No item is lost when a capture or integration fails; it is retried and the failure alerts support (NFR-AVL-11). |
| QP-23 | Each degradation row has a fault-injection test. |

### Observability
| ID | Rule |
|---|---|
| QP-24 | Services and connectors emit traces, metrics and logs using OpenTelemetry. |
| QP-25 | One correlation ID is created in the browser (or at the first service) and carried through every hop to the target system. It appears in every log line and in the error shown to the user. |
| QP-26 | Telemetry holds no personal data, opinion field, message body or token. Record IDs only. |
| QP-27 | Each service has a dashboard and alerts for error rate, latency, queue depth, connector health and AI spend (NFR-AI-09). |
| QP-28 | Telemetry is stored in an Australian region inside the client's environment (NFR-ARC-01). |

### Test data
| ID | Rule |
|---|---|
| QP-29 | Tests use the synthetic data packs only (SIM-PRN-01, NFR-SEC-D07). Generation uses a fixed seed (SIM-PRN-07). No real person, address, phone number or email domain (SYN-SAF-01, SYN-SAF-06). |

## Stop conditions
A budget cannot be met by the approved design, a test would need real data, or a check must be weakened to pass.
