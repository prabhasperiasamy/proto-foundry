---
name: power-platform-dataverse
description: "Plan or change Dataverse tables, columns, security roles or teams, Power Automate flows, Power BI reports, Copilot Studio agents or Power Platform solutions, or assess a proposal to use Dynamics 365 or Power Pages. Use it whenever a task mentions Dataverse, a table or column, a flow, a solution, a security role, row-level or column security, Power BI, Copilot Studio or an environment variable."
license: Proprietary
---
<!-- id: J-skill-power-platform-dataverse | version: 2.7.0 | owner: architect | stage: plan,implement | status: draft -->
# Power Platform, Dataverse and Dynamics 365

## Why this matters
Dataverse and SharePoint are the system of record and they enforce the access model. A change that drifts from the approved data model or security design breaks ring-fencing everywhere at once, including in reports and AI answers.

## When to use
- A task touches `solutions/` or `reporting/`.
- A plan changes the Dataverse data model or security roles.

## Inputs
- `governance/standards/m365-power-platform-guardrails.md` (rules MS-16 to MS-29)
- `.github/instructions/power-platform-solution.instructions.md`
- Functional Specification sections 2.2, 4 and 5
- The feature's `data-model.md`

## Procedure
1. Check the change against `data-model.md` and the access model. Anything not there is a G3 change request.
2. Decide where it lives: core solution (same for every client) or client-settings solution (NFR-ARC-10).
3. Edit unpacked solution source only. Use environment variables and connection references for anything that differs by environment (MS-22).
4. For security: one owning team per scope and sensitivity; responsible person as a separate field (MS-17).
5. For flows: retry, no lost item, alert on failure, and request-limit headroom (MS-21, MS-23).
6. For reports: apply row-level security matching the hub's scope and sensitivity (MS-24).
7. For AI: sources, user permissions, labels and in-region processing (MS-26, MS-27); a new assistant needs approval first (MS-29).
8. List every **[Confirm]** platform behaviour the change depends on, for a person to check against current documentation.

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Never sign in to, import to or export from a live environment.
- Dynamics 365, Power Apps and Power Pages each have a connector (CON-19, CON-20, CON-21), built and tested against its mock. Never switch one to live or work against a real environment; what the hub does with each is still an open item.

## Output
- Solution source changes and tests.
- A list of platform behaviours to confirm.

## Stop conditions
- Access to a live environment is needed; a connector is outside the data loss prevention policy; the change is not in the data model.

## Examples
- Good: A new column added to the core solution with its column-security profile and a test.
- Bad: Hard-coding the client's sensitivity levels into a core flow.
