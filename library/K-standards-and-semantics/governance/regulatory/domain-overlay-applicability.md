<!-- id: K-domain-overlay | version: 2.4.0 | owner: compliance-owner | stage: constitution,plan | status: draft -->
# Domain overlay — which energy-sector rules apply to this product

## Purpose
Record, item by item, which parts of the *Governance Pack v2 (DNSP)* apply to SRIH, so agents do not build controls for data the product never holds, and do not skip ones it needs.

## Why this file exists
The pack is written for a customer-facing CRM at an NSW electricity distributor. SRIH is different in three ways:

1. **It manages relationships with government stakeholders, not electricity customers.** Customer CRM replacement is out of scope (Functional Specification 1.5).
2. **It is a client-neutral UST product.** Client specifics are settings (decision D9). Evoenergy is the first client, not the only one.
3. **The first client is in the ACT.** NSW instruments in the pack do not apply as written.

So the product keeps a short core, and each client adds an overlay.

## Layers

| Layer | Holds | Where |
|---|---|---|
| Product core | Rules true for every client | Constitution, `governance/standards/` |
| Sector overlay | Rules for an electricity network business | This file, `obligations-register.yaml` |
| Client overlay | The client's ring-fence scopes, sensitivity levels, retention, brand | Client settings solution (NFR-ARC-10); never in core code |

## Applicability decisions

Each row needs the compliance owner's sign-off. Until then the status is **Proposed**.

| Pack item | Decision | Reason | Effect on the build |
|---|---|---|---|
| Ring-fencing of information | **Applies** | NFR-RF-01 to 05, FS-ACC-03, FS-ACC-11 | Scope and sensitivity enforced on every surface; test pack at every release (`REG-001`) |
| Data sovereignty (Australia only) | **Applies** | NFR-ARC-02, NFR-AI-01 | Residency recorded for every service, SaaS product and model; non-Australian regions blocked (`REG-002`) |
| Privacy by design | **Applies** | NFR-PRV-01 to 06 | Privacy assessment before pilot; opinion fields column-secured (`REG-003`) |
| Automated decision-making transparency | **To confirm** | Priority score, sentiment and AI suggestions may qualify | Flag every such feature in its spec; complete D12 (`REG-004`) |
| Critical-infrastructure security (SOCI, AESCSF) | **To confirm** | The client is a network operator; NFR-SEC-S08 asks for SOCI reporting support | Control mapping and incident route supplied by the client (`REG-005`) |
| Engagement records as regulatory evidence | **To confirm** | Regulatory case management is out of scope, but records may still be cited | Keep confirmed records tamper-evident with provenance (NFR-SEC-D06) (`REG-007`) |
| Regulatory treatment of cost (cost allocation, incentive schemes) | **To confirm** | The client's finance and regulatory team own this | Cost model D13 carries a classification field; no agent decides it |
| Life support data | **Not applicable** | No customer or health data is held (FS-DM-07) | A "never" rule: such data must not enter the hub (`REG-009`) |
| National Metering Identifiers, premises, billing | **Not applicable** | Customer CRM is out of scope | A "never" rule; no validators or generators are built |
| Outage, asset, spatial and works systems (OMS, ADMS, GIS) | **Not applicable** | No such integration is in the baseline | Not in the integration catalogue; adding one needs NFR-INT-02 approval |
| Operational technology boundary | **Applies as a prohibition** | NFR 5.5: the hub is not an OT system | No route to OT or market systems, ever (`REG-010`) |
| Common Information Model (IEC 61968 / 61970) mapping | **Not applicable** | No network-asset or usage-point data is held | No CIM mapping skill is included |
| Major-event surge profile | **To confirm** | Baseline load is 200 concurrent users (NFR-PERF-01); no surge figure is given | Add a surge figure only if the product owner supplies one |
| NSW licence conditions | **Not applicable as written** | The first client is in the ACT | The compliance owner names the ACT instruments that apply and adds them to the register |
| WCAG 2.2 AA | **To confirm** | The baseline says WCAG 2.1 AA (NFR-UX-01) | Build to the baseline; record 2.2 as a proposal |

## Rules
1. Agents treat every **To confirm** row as an open question and list it in the gate pack. They never choose.
2. A row marked **Not applicable** is a boundary, not a gap. If a task would bring that data or system in, stop: it is a scope change (prompt G03).
3. Nothing client-specific goes into core code or core standards. It goes into settings.
4. When a second client is onboarded, copy the table, re-decide each row, and keep both overlays.

## Stop conditions
A feature needs data or a system listed here as Not applicable, or relies on a To confirm row being decided one way.
