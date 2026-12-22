<!-- id: D10 | version: 2.7.0 | owner: architect | stage: plan | status: draft -->
# Architecture document — `docs/architecture/architecture.md` (system) or `specs/<NNN>/architecture/architecture.md` (feature)

Fill-in template, loosely following arc42. Diagrams are Mermaid text so they can be reviewed in a pull request. Show only what the approved plan and the integration catalogue support. Label statements Source, Assumption or Proposal.

## 1. Goals and scope
- Business outcomes served (BI IDs):
- In scope / out of scope:

## 2. Constraints
| Constraint | Source ID |
|---|---|
| Runs in the client's tenant, Australia only | NFR-ARC-01, NFR-ARC-02 |

## 3. Context (conceptual view)
Who uses the system and which systems it talks to. Use glossary terms and catalogue IDs (`SYS-…`).
```mermaid
flowchart LR
  user["<persona>"] --> hub["<system>"]
  hub --> sys["<SYS-nnn external system>"]
```

## 4. Containers
The deployable parts: web app, services, connectors, stores. For each: purpose, technology (from the radar), processing location.
| Container | Purpose | Technology | Processing location | Owner |
|---|---|---|---|---|

## 5. Components (only where a container needs explaining)

## 6. Integration decisions
| Touchpoint | Target (SYS ID) | Pattern (direct / BFF / connector) | Why (IA-01 matrix row) | Contract file |
|---|---|---|---|---|

## 7. Sequence diagrams (one per integration flow)
Each shows the happy path, sign-in, throttling and retry, and failure.
```mermaid
sequenceDiagram
  participant U as User
  participant W as Web app
  participant B as Backend-for-frontend
  participant C as Connector
  participant T as Target system
  U->>W: action
  W->>B: request (user token, correlation ID)
  B->>C: port call
  C->>T: call
  T-->>C: 429 Retry-After
  C-->>C: wait, retry (bounded)
  T-->>C: 200
  C-->>B: canonical result
  B-->>W: response
```

A direct call from the web app, where the plan lists one (NFR-INT-06):
```mermaid
sequenceDiagram
  participant U as User
  participant W as Web app
  participant M as Microsoft service
  U->>W: action
  W->>M: request (the user's own delegated token)
  M-->>W: 429 with a retry time
  W-->>U: "busy, trying again"
  W->>M: retry after the wait (bounded)
  M-->>W: 200
```

### Connector modes
| Connector (`CON-…`) | Simulated: mock | Sandbox: test system (or none) | Live: where, and approved by |
|---|---|---|---|

## 8. Data flow and trust boundaries
Mark each boundary and the data classes that cross it. This feeds the threat model (D04).
| Flow | From → to | Data classes | Boundary crossed | Control |
|---|---|---|---|---|

## 9. Access model
How role, action, scope and sensitivity are applied on each surface.

## 10. Deployment
Environments, regions, pipeline, what differs between simulation and client (settings only).

## 11. Quality: performance, reliability, observability
Budgets touched (IDs), degradation table, correlation ID path.
| Dependency down | What still works | What the user is told |
|---|---|---|

## 12. Decisions (ADRs)
| ADR | Decision | Status |
|---|---|---|

## 13. Risks, assumptions and open questions
| ID | Item | Owner | Due |
|---|---|---|---|

## Sources used
| Path | Version | SHA-256 (12) |
|---|---|---|
