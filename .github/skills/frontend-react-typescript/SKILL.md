---
name: frontend-react-typescript
description: "Plan or build anything in the React and TypeScript web app under apps/web: screens, components, hooks, forms, lists, the activity feed, sign-in with MSAL, calls to the backend-for-frontend, masked and sensitive fields, loading and error states, accessibility and performance budgets. Use it whenever a task mentions a screen, page, component, UI, front end, Teams tab or anything the user sees, and before adding any package or network call to the web app."
license: Proprietary
---
<!-- id: J-skill-frontend-react-typescript | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Frontend (React and TypeScript)

## Why this matters
The browser is the one place an attacker fully controls. Keeping secrets and access decisions out of it, and showing only what the server already allowed, is what lets the same ring-fencing rules hold on every screen.

## When to use
- A task touches `apps/web/`.
- A plan needs a frontend design for a feature.

## Inputs
- `governance/standards/frontend-standard.md` (rules `FE-`)
- The feature's `spec.md`, `plan.md` and contracts
- Functional Specification section 9 (design tokens, shell, screens, components)
- `governance/standards/technology-radar.yaml`

## Procedure
1. Find the screen and components in the Functional Specification section 9 and the acceptance criteria in `spec.md`.
2. Place the work in `apps/web/src/features/<feature>/`: components, hooks, `api/`, tests (FE-01, FE-02).
3. Generate API types from the contract. Call the backend-for-frontend through the typed client (FE-04, FE-10). A direct call to a Microsoft service is allowed only if it meets NFR-INT-06 and is in the plan's list of direct calls; put it in `apps/web/src/shared/direct/`.
4. Build each data view with its four states: loading, empty, error, AI unavailable (FE-13).
5. Show sensitivity, AI labels and sources, and masked fields exactly as the server sends them (FE-15, FE-16).
6. Style from design tokens only. Check keyboard use, focus and contrast (FE-26, FE-27).
7. Write tests through what the user sees: unit, component per state, accessibility, end to end per acceptance criterion (FE-34, FE-35).
8. Check the bundle and lab budgets if the route is new (FE-32, FE-33).

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- The browser holds no secret and decides no access (FE-07, FE-14).
- No package that is not on the radar.

## Output
- Components, hooks, API module and tests in the feature folder.
- A note of any budget or accessibility result for the gate pack.

## Stop conditions
- The task needs a direct call that is not in the plan's list, a secret in the browser, or a design not in the specification.

## Examples
- Good: A `useCommitments` hook calling the typed client; the list component only renders.
- Bad: A component that calls Microsoft Graph with a token read from `localStorage`.
