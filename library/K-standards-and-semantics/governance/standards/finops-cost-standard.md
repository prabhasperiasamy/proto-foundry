<!-- id: K-std-finops | version: 2.7.0 | owner: cost-owner | stage: plan,implement | status: draft -->
# Cost standard (build cost, run cost, capex and opex)

## Purpose
Make the cost of every design choice visible before it is approved, keep running cost inside a budget, and record how each cost is classified.

Rules are **Proposed** unless a baseline ID is cited. Nothing here is accounting advice: classification decisions belong to finance.

## Rules

### Estimate before approval
| ID | Rule |
|---|---|
| FO-01 | Every plan has a cost model (template D13) covering build, licences, platform usage, AI usage and managed service, over three years (NFR-LIC-02, NFR-LIC-03). |
| FO-02 | Reuse licences the client already holds; the design causes no material licence increase (NFR-LIC-01). A design that needs a new licence type says so on the first page of the plan. |
| FO-03 | Every new licence, premium connector, SaaS tier, compute or storage tier and AI charge is added to `licence-consumption-register.yaml` with quantity and unit cost before build. |
| FO-04 | When two designs meet the requirement, the plan shows the cost of both. Cheaper wins unless the plan gives a reason. |

### Capital and operating cost
| ID | Rule |
|---|---|
| FO-05 | Each cost line in D13 carries a **proposed** class: build (possible capital expenditure) or run (operating expenditure). Finance confirms the class; agents never decide it. |
| FO-06 | Lines are tagged so finance can apply its own rules: new capability, enhancement, maintenance, configuration of a cloud service, licence, usage. |
| FO-07 | For a regulated client, the regulatory treatment of a cost can differ from the accounting treatment. The client's finance and regulatory team classify it; the cost model only supplies the breakdown they ask for. |
| FO-08 | Costs shared between clients of the product (core) and costs specific to one client (settings, onboarding) are kept in separate lines (NFR-ARC-10). |

### Guardrails on running cost
| ID | Rule |
|---|---|
| FO-09 | Every environment has a monthly budget with alerts at 70% and 90%. |
| FO-10 | AI spend is capped, metered monthly, alerts at 70% and 90%, and pauses at the cap while manual work continues (NFR-AI-09). |
| FO-11 | Capacity alerts fire at 70% and 85% of entitlement (NFR-CAP-02). |
| FO-12 | Every Azure resource is tagged: owner, environment, cost centre, feature, and core or client. An infrastructure check for missing tags is to be added with the first infrastructure code; until then the reviewer checks it (review E14). |
| FO-13 | Non-production environments scale down or stop outside working hours unless the plan says why not. |
| FO-14 | A pull request that changes infrastructure shows its monthly cost change. Above `<threshold set by the cost owner>` it needs the cost owner's review (review E14). |
| FO-15 | Design for the platform limits you pay for: batch, cache and use delta queries before buying a higher tier (NFR-PERF-10). |

### Reporting
| ID | Rule |
|---|---|
| FO-16 | Monthly cost is reported by environment, feature and client, in the format the cost owner chooses. |
| FO-17 | The cost of the development agents themselves (tokens, seats) is tracked per feature (observability measure "cost per completed task"). |

## Stop conditions
A task adds a charge that is not in the register, exceeds a budget, or needs a cost classified before finance has decided.
