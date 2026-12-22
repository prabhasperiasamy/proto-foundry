<!-- id: K-charter | version: 2.7.0 | owner: product-owner | stage: all | status: draft -->
# Governance charter

## Purpose
Name who owns each governance asset, who approves each kind of decision, and how the rules change.

## Scope
The Stakeholder Relationship Intelligence Hub (SRIH) product: frontend, backend services, connectors, Microsoft 365 and Power Platform components, data stores, reporting, SaaS integrations, and the agents that help build them.

## Decision rights

A = approves (accountable), C = must be consulted. Names and stand-ins go in `governance/gate-model.md` and CODEOWNERS.

| Decision | Product owner | Architect | Tech lead | Security lead | Privacy / compliance owner | Cost (FinOps) owner | Client representative |
|---|---|---|---|---|---|---|---|
| Baseline scope and requirements (G0, G2) | A | C | C | | C | | C |
| Constitution and standards (G1) | C | A | A | C | C | C | |
| Architecture, technology radar, ADRs (G3) | C | A | C | C | | C | |
| New Graph permission, connector or external system | | A | C | A | C | | A |
| Ring-fencing rules and data classes | C | C | | C | A | | A |
| Data residency of any service, SaaS product or AI model | | C | | A | A | | A |
| Cost estimate, licence change, capex/opex treatment | C | C | | | | A | A |
| Code merge (G5) | | | A (code owner) | C on sensitive paths | | | |
| Agent, model or MCP server allowed for development | | C | A | A | C | | |
| Release (G7): the delivery lead or change board approves the gate; the client representative approves the Production release | C | C | C | C | C | | A |

Two roles on one gate means two different people.

**One person in every role.** A project with a single person may let that person hold every role and approve every gate, but only under a recorded waiver: `governance/decisions/single-approver-waiver.yaml` (template F13), naming the person, the compensating controls and an expiry date. While it is in force:
- an independent review agent, which did not build the work, reviews each stage before the person approves it, and its findings are in the gate pack;
- every approval is still bound to the exact files by hash, and nothing is auto-approved;
- the release gate (G7) is not covered: a client release needs the client representative.
The waiver ends when a second person joins or on its expiry date, whichever is first.

## Review boards

| Board | Members | Meets | Decides |
|---|---|---|---|
| Architecture review | Architect (chair), tech lead, security lead | At each G3 and on request | Plans, ADRs, radar changes, integration pattern choices |
| Security and privacy review | Security lead (chair), privacy / compliance owner | At G3, G5 on sensitive paths, G7 | Threat models, privacy and automated-decision assessments, new permissions |
| Cost review | Cost owner (chair), product owner | At G3 and when a PR changes cost | Estimates, licence register, budget alerts |

A board is a named group of people. An agent can prepare its pack; it is never a member.

## Owners of the governance assets

| Asset | Owner |
|---|---|
| Constitution | Tech lead and architect |
| `governance/standards/**` | Architect; security files owned by the security lead; cost files by the cost owner |
| `governance/semantics/**`, `governance/harness/glossary.yaml` | Product owner |
| `governance/regulatory/**` | Privacy / compliance owner |
| `governance/gates/gate-catalogue.yaml` | Tech lead |
| `governance/agentic/**` | Security lead |
| Skills, path rules, role agents, hooks | Tech lead; security lead for hooks |

## How rules change

1. A change to any file in this charter's table is a pull request reviewed by the owner (CODEOWNERS enforces this).
2. Version numbers follow semantic versioning: major when a rule is removed or weakened, minor when a rule is added, patch for wording.
3. A change to an approved standard is a change request (F14). It lists the open features that must be re-checked.
4. An exception is a waiver (F13) with an owner, a compensating control and an expiry date. Agents cite the waiver ID whenever they rely on it.
5. A waiver granted by this project is not a regulator-granted waiver. Regulator waivers are recorded in `governance/regulatory/obligations-register.yaml` by the compliance owner.

## Definition of Ready (a task may start)

- G4 is valid for the feature.
- The task names its requirement IDs, its files and its test.
- Every contract, data class and permission the task needs is already approved.

## Definition of Done (a task may be ticked)

- The test was written first, failed, and now passes.
- Build, lint, type check and security scan pass in this session.
- The code meets `governance/standards/code-readability-standard.md`; a human developer on the pair has read it.
- Documents and diagrams touched by the change are updated in the same pull request.
- No new dependency, permission, region, connector or cost was added without its approval record.

## Stop conditions
A decision in the table has no named approver; or two people named for one gate are the same person and no single-approver waiver is in force.
