# Traceability ID scheme

| Prefix | Item | Defined in |
|---|---|---|
| `BI-###` | Business intent outcome | Baseline business intent |
| `FR-###` or `FS-<AREA>-##` | Functional requirement | Baseline functional spec, carried into `spec.md` |
| `NFR-###` or `NFR-<AREA>-##` | Non-functional requirement | Baseline NFR spec, carried into `spec.md` and `plan.md` |
| `US-###` | User story / scenario | `spec.md` |
| `AC-###` | Acceptance criterion | `spec.md` |
| `ADR-###` | Architecture decision | `docs/adr/` |
| `T###` | Task | `tasks.md` (Spec Kit native) |
| `RISK-###`, `DEC-###`, `CR-###`, `WVR-###` | Risk, decision, change request, waiver | `governance/` |
| `REG-###` | Regulatory obligation | `governance/regulatory/obligations-register.yaml` |
| `GTE-<AREA>-##` | Gate control | `governance/gates/gate-catalogue.yaml` |
| `SYS-###` | External system | `governance/semantics/integration-catalogue.yaml` |
| `CON-##` | Connector (one per backend) | Integration Simulation Specification section 3.2; `governance/semantics/integration-catalogue.yaml` |
| `IT-##`, `IT-###` | Integration test scenario | Integration Simulation Specification section 9 |
| `D##`, `S##` | Product decision, simulation decision | Functional Specification 1.3; Integration Simulation Specification 1.2 |
| `GR-S##`, `GR-B##`, `GR-O##` | Agent guardrail | `governance/harness/guardrails.md` |
| `CV-##` | Component vetting rule | `governance/agentic/component-vetting-policy.md` |
| `LIC-###` | Licence or usage charge | `governance/standards/licence-consumption-register.yaml` |
| `RD-`, `FE-`, `BE-`, `IA-`, `CF-`, `MS-`, `API-`, `DS-`, `SAAS-`, `SC-`, `DC-`, `QP-`, `FO-`, `AP-` + `##` | A rule in a standard | `governance/standards/`, `governance/agentic/` |

Use the ID style your baseline already uses. Plain (`FR-012`) and area-qualified (`FS-CAP-01`, `NFR-SEC-12`) IDs are both checked by `check_traceability.py`; do not convert one to the other. A number may carry one leading letter (`NFR-SEC-A09`). Extra prefixes your baseline uses (for example `SIM`, `SYN`) go one per line in `governance/trace-prefixes.txt`.

Rules
1. Keep baseline IDs unchanged. Never renumber.
2. Every functional or non-functional ID in `spec.md` cites its baseline source: `(src: FR-012 @ functional-spec v1.3)` or `(src: FS-CAP-01 @ functional-spec v1.1)`.
3. Every task lists the IDs it delivers: `T014 [FR-012, AC-031]`.
4. Every test names the IDs it proves, in its name or a tag: `test_fr_012_...`, `test_fs_cap_01_...` or `@trace FS-CAP-01`.
5. A spec lists the `REG-` IDs it touches; a plan's Constitution Check lists the `GTE-` controls. Review findings cite the standard's rule ID.
6. `governance/scripts/check_traceability.py` reports any functional or non-functional ID with no task or no test.
