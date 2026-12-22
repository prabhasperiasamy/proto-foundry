<!-- id: K-agent-authority | version: 2.8.0 | owner: security-lead | stage: all | status: draft -->
# Agent authority matrix

## Purpose
One table that says, for each kind of action, whether an agent may do it alone, must ask first, or may never do it. `governance/harness/tool-policy.yaml` holds the tool-level settings; this file is the plain-words view by subject.

## The three levels

| Level | Meaning |
|---|---|
| **Alone** | The agent may do it inside its role, stage and approved task, and reports it in the status block |
| **Ask first** | The agent stops, explains, and a named person approves in writing (an ADR, a change request or a register entry) before the action |
| **Never** | Not available to an agent under any instruction. Enforced by a hook, permission rule, branch rule or CI check |

## Matrix

| Subject | Alone | Ask first | Never |
|---|---|---|---|
| **Frontend** (`apps/web`) | Components, hooks, styles from tokens, tests for an approved task | A new package; a new route not in the plan; a direct call to an external system; a change to sign-in | Put a secret in browser code; store tokens in `localStorage`; turn off the content security policy |
| **Backend services** | Endpoints, domain rules and tests for an approved task | A new service; a new dependency; a new background job; any change to an authorisation rule | Move an access check to the client; log tokens or personal data |
| **Connectors** | Build, map and test any connector in the integration catalogue in `simulated` mode, including one whose entry is `not_approved` | A connector for a system with no catalogue entry; a new data class sent to a target; anything in `sandbox` mode (a person runs it) | Switch a connector to `live`; call a production endpoint; connect to operational technology or market systems |
| **Mock services** | Build and change a mock and its seed in `mocks/` and `data/synthetic/`; start every mock locally | Change what a mock leaves out compared with the real interface (it must be listed) | Put mock code in a deployable package; make a mock accept a real token or issue one that works on a real system; put real data in a seed |
| **Microsoft Graph and Entra** | Use a scope already `approved` in the register | Add or widen a scope; add an app registration; change consent | Add an application-wide mailbox or calendar permission; sign in to a client tenant |
| **Dataverse and Power Platform** | Edit unpacked solution source for an approved task | A new table, column, security role or relationship not in `data-model.md`; a new connector or policy exception | Import to, export from or edit a live environment |
| **Databases and warehouse** | Queries for an approved schema; the migration script for a change the plan already approves | A schema change the plan does not name; a new store; a new load; a change to retention | Run a migration against a shared or production store; copy production data |
| **Reporting** | Report pages and measures in the approved model | A new measure definition; a change to row-level security | Publish to a workspace; remove a security rule |
| **SaaS products** | Work against the mock | Any new product, API tier or webhook | Send hub data to an unapproved product; hold a vendor key outside the vault |
| **Ring-fencing and sensitivity** | Tests that prove a rule | Any change to scope, sensitivity or column-security rules or their settings | Weaken or bypass a rule; widen what the AI can see |
| **Data residency** | Use an allowed Australian region | A new region within Australia; a new service or model | Deploy to, or send data to, a region outside Australia |
| **In-product AI** | Edit a prompt or topic for an approved task | A new knowledge source, model, tool or agent; a change to AI field modes | Enable web search; let the AI act without a person confirming |
| **Infrastructure** | Write infrastructure code. A person runs a plan or what-if, since it needs a sign-in | Any new resource type; anything that changes cost above the threshold | Apply, deploy or destroy |
| **Tests and checks** | Add tests; fix a failing test by fixing the code | Change a threshold or budget | Weaken, skip or delete a test or check to pass |
| **Test data** | Use the synthetic data packs | Add to the synthetic data generator | Use real data, real people, real addresses or real domains |
| **Governance files** | Read them | Propose a change in a draft under `governance/packs/` | Edit the constitution, standards, registers, approvals, hooks, skills, CODEOWNERS or CI |
| **Git and delivery** | Commit to the feature branch. Under a delegation record that allows wave approvals (constitution Article 2.1): push `sdd/*` branches, merge a feature into its wave branch, and open the wave's pull request | Push any other branch, and open a draft pull request | Merge into the base or `main`, approve outside a delegation, release, force-push, rewrite history, commit to `main` |
| **Cost** | Estimate from the register | A new licence or usage charge | Decide capital or operating classification |

## Rules
1. When an action fits two rows, the stricter level applies.
2. "Ask first" means stop and wait. It does not mean ask and carry on.
3. A "Never" that is found to be possible is a defect in the harness: report it (prompt G08) and do not use it.
4. This matrix and `tool-policy.yaml` must agree. A difference is a defect.

## Stop conditions
An action is not in the matrix, or sits at "Ask first" or "Never".
