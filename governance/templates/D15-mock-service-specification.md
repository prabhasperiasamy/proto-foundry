<!-- id: D15 | version: 2.7.0 | owner: tech-lead | stage: plan | status: draft -->
# Mock service specification — `mocks/<backend>/SPEC.md`

Fill-in template. One per mock service. A mock stands in for a backend in simulated mode; it is test code and never ships.

## 1. Identity
| Field | Value |
|---|---|
| Mock name | |
| Stands in for (catalogue ID) | `SYS-…` |
| Serves connector | `CON-…` |
| Wave | 1 / 2 / 3 |
| Version of this mock | |
| Version or date of the real interface it copies | |

## 2. Operations offered
Only the operations the connector uses.
| Operation | Real address and method it copies | Notes |
|---|---|---|

Contract file (the same one the connector's contract tests read):

## 3. State and seed
| What it holds | Seeded from (Synthetic Data Specification content type) | Reset returns it to |
|---|---|---|

## 4. Access copy
Which rules the mock applies so that a seeded user sees only what they should (own mailbox, records in scope, hidden fields empty). This is a copy for early warning, not evidence.
| Rule copied | How |
|---|---|

## 5. Fault modes
| Mode | Behaviour |
|---|---|
| Down | |
| Slow | |
| Throttled | Reply and retry time, as the real interface gives them |
| Bad data | |
| Duplicate | |

## 6. What this mock leaves out
Everything the real backend does that the mock does not. Each line is something a person must confirm in sandbox mode.
| Left out | Why it matters | Confirmed in sandbox by |
|---|---|---|

## 7. Safety checks
- [ ] Holds synthetic data only
- [ ] Accepts mock tokens only; refuses a real token
- [ ] Lives under `mocks/`; no product code imports it; not in any deployable package
- [ ] Starts with the other mocks from one command, with no tenant and no internet
- [ ] Carries the "SIMULATED DATA" marker on anything it returns for display

## 8. Tests
| Test | Result |
|---|---|
| Connector contract tests pass against the mock | |
| Each fault mode behaves as specified | |
| A real-looking token is refused | |
| Same contract tests give the same result in sandbox (run by a person) | |
