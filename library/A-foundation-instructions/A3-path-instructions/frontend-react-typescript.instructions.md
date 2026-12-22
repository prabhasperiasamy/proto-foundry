---
applyTo: "apps/web/**"
---
<!-- id: A3-frontend-react-typescript | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — frontend (React and TypeScript)

## Purpose
Extra rules when working on files matching `apps/web/**`. The detail is in `governance/standards/frontend-standard.md` (rules `FE-`) and `code-readability-standard.md` (rules `RD-`). These are the rules most often broken. Adjust the glob to your repo layout at G3.

## Rules
1. Components render; hooks hold state and data; `api/` modules call the backend-for-frontend. A component never calls `fetch` (FE-02).
2. The browser holds no secret, key or application-only permission. Tokens stay in the MSAL cache; never `localStorage` (FE-07). The write hook blocks secrets here.
3. Request only the backend-for-frontend scope. Calling Microsoft Graph or any other system from the browser is a direct call: it is allowed only where NFR-INT-06 permits, needs the integration decision matrix, a register entry and a line in the plan's list of direct calls (FE-08, IA-01).
4. The server decides what a user may see. Show masked fields as masked; never fetch a value "just in case" (FE-14, FE-15).
5. Feed, mention and reaction views show only records the user may open, render user text as text, and never show opinion fields in previews (FE-19 to FE-22).
6. Every data view has loading, empty, error and "AI unavailable" states (FE-13).
7. Colours and spacing come from design tokens. Colour is never the only signal for status, AI content or sensitivity (FE-16, FE-26).
8. Every control works by keyboard with a visible focus; screen text uses glossary terms in plain English (FE-27, FE-28).
9. Types for API data are generated from the contract. No `any` (FE-04, RD-21).
10. A new package needs to be on the technology radar or have an approved ADR.

## Stop conditions
Stop and raise G01 if a task needs a secret in the browser, a direct external call not in the plan, `dangerouslySetInnerHTML`, or a package not on the radar.
