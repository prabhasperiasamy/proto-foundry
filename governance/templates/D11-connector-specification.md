<!-- id: D11 | version: 2.7.0 | owner: architect | stage: plan | status: draft -->
# Connector specification — `connectors/<system>/SPEC.md`

Fill-in template. One per connector. The certification checklist at the end is ticked by a person before the connector may be set to `live`.

## 1. Identity
| Field | Value |
|---|---|
| Connector name | |
| Connector ID | `CON-…` |
| Target system (catalogue ID) | `SYS-…` |
| Wave | 1 / 2 / 3 |
| Mock service (its specification, D15) | |
| Acts as | The signed-in user / the service (give the reason and the permission) |
| Owner | |
| Requirement IDs served | |
| Live in release | F / MVP / R2 / R3 / none yet |
| Approvals for the target (NFR-INT-02) | link to record, or "Microsoft 365 baseline (NFR-INT-01)" |

## 2. Pattern and port
- Integration pattern and the matrix row that decided it (IA-01):
- Port (interface) implemented:
- Called by:

## 3. Operations
| Operation | Direction (read / write) | Target endpoint | Sync or async | Idempotent? |
|---|---|---|---|---|

## 4. Authentication and permissions
| Identity used | Type (delegated / application / key) | Permission or scope | Register entry |
|---|---|---|---|

## 5. Data
| Canonical field | Data class | Sent to target? | Reason |
|---|---|---|---|
- Data classes the target may receive (from the catalogue):
- Processing location of the target:

## 6. Limits and behaviour
| Item | Value | Source |
|---|---|---|
| Rate limit | | vendor documentation, dated |
| Time-out | | |
| Retries and back-off | | IA-09 |
| Circuit breaker | | IA-10 |
| Freshness (how old data may be) | | QP-18 |

## 7. Errors
Map each vendor error to the shared taxonomy: unauthorised, forbidden, not_found, conflict, throttled, unavailable, timeout, bad_data, duplicate.
| Vendor response | Taxonomy | What the hub does |
|---|---|---|

## 8. Modes
| Mode | Address (setting name) | Data | Available? |
|---|---|---|---|
| simulated | | synthetic | |
| sandbox | | synthetic | |
| live | | real | client environments only |

## 9. Tests
| Test | Simulated | Sandbox |
|---|---|---|
| Contract (parity) | | |
| Fault: down / slow / throttled / bad data / duplicate | | |
| Classification filter | | |
| No item lost on failure | | |
| One request identifier reaches the target's log | | |

## 10. What the simulation cannot prove (SIM-PRN-09)

## 11. Operations
How to tell it is down, what the hub does meanwhile, how to replay failed items.

## 12. Certification checklist (ticked by a person; see `connector-framework-standard.md`)
- [ ] Catalogue entry complete, with owner, data classes and residency
- [ ] Approvals for the target system recorded
- [ ] Contract approved and lint clean
- [ ] Mapping spec reviewed by the data owner
- [ ] Parity tests pass in simulated and sandbox
- [ ] All five fault modes tested; no item lost
- [ ] Permissions least privilege and in the register
- [ ] Classification filter tested
- [ ] Telemetry visible end to end with the correlation ID
- [ ] Rate-limit headroom shown
- [ ] Threat model updated; security lead has reviewed
- [ ] Run book complete

Certified by: ____  Date: ____
