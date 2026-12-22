<!-- id: K-std-frontend | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Frontend standard (React and TypeScript)

## Purpose
Rules for the single-page app in `apps/web/`: structure, sign-in, data access, the social-style activity views, accessibility and performance.

Rules are **Proposed** unless a baseline ID is cited. The custom web app is decision D10 in the draft specifications; this standard is approved once the client approves that decision (NFR-ARC-03).

## Rules

### Structure
| ID | Rule |
|---|---|
| FE-01 | Organise by feature, not by file type: `apps/web/src/features/<feature>/` holds that feature's components, hooks, API calls and tests. Shared pieces live in `apps/web/src/shared/`. |
| FE-02 | Three kinds of module, kept apart: **components** (render only), **hooks** (state and data), **api** (calls to the backend-for-frontend). A component never calls `fetch`. The few approved direct calls to a Microsoft service live in `apps/web/src/shared/direct/` and nowhere else (FE-08). |
| FE-03 | Function components and hooks only. No class components. |
| FE-04 | TypeScript strict mode. Types for API data are generated from the OpenAPI contract, never written by hand. |
| FE-05 | Follow `code-readability-standard.md`. A component that needs more than about 150 lines is split. |

### Sign-in and tokens
| ID | Rule |
|---|---|
| FE-06 | Sign in with Entra ID through MSAL, using the authorization code flow with PKCE (NFR-SEC-A01). No local accounts, no other identity library. |
| FE-07 | The browser never holds a client secret, a key or an application-only permission. Tokens stay in MSAL's cache in session storage; never in `localStorage`, a cookie the app sets, or app state. |
| FE-08 | The app asks only for the scopes of its own backend-for-frontend. It does not ask for Microsoft Graph or SaaS scopes unless the call meets all four conditions of NFR-INT-06, the integration decision matrix (IA-01) allows it, it is in the plan's list of direct calls, and the scope is in the Graph permission register. |
| FE-09 | Multi-factor authentication and device rules come from Conditional Access (NFR-SEC-A02). The app handles the "interaction required" response by sending the user to sign in again; it never retries silently in a loop. |

### Data access and state
| ID | Rule |
|---|---|
| FE-10 | All server data goes through one typed API client per backend. Server state lives in the server-state library; do not copy it into a global store. |
| FE-11 | Global client state is kept small: the signed-in user, the active scope, user preferences. Everything else is local to a feature. |
| FE-12 | Every list is paged or virtualised. Never load an unbounded set (year-3 volumes in NFR 3.1). |
| FE-13 | Every request shows loading, empty, error and "AI unavailable" states (NFR-AVL-10). Each route has an error boundary. |

### Access, ring-fencing and sensitive fields
| ID | Rule |
|---|---|
| FE-14 | The server decides what a user may see. The frontend only hides what the server already withheld; it is never the control. |
| FE-15 | A field the user is not cleared for arrives masked from the server and is shown as masked (FS-ACC-05). The frontend never receives the real value "just in case". |
| FE-16 | Every record view shows its sensitivity level, and AI-made content carries its label and sources (NFR-AI-06). Colour is never the only signal (NFR-UX-04). |
| FE-17 | No record data, personal data or token in the URL, in analytics events or in browser logs. |
| FE-18 | Export actions are shown only when the server says the user holds the export right, and each export is a server call that is logged (FS-ACC-02). |

### Social-style views (activity feed, mentions, reactions)
| ID | Rule |
|---|---|
| FE-19 | A feed item is a view of an existing record (interaction, commitment, risk). It adds no new place where data is stored and no new access path: an item appears only if the user may open the record behind it. |
| FE-20 | User-written text is shown as text. Never render it as HTML. If rich text is required by the spec, sanitise it on the server and again before display. |
| FE-21 | Nothing leaves the organisation: no public sharing, no external embeds, no third-party widgets (the intent says the system sends nothing outside the business on its own). |
| FE-22 | Opinion about a named person (sentiment, comments) is never shown in a feed preview or notification text (NFR-PRV-04). |

### Security in the browser
| ID | Rule |
|---|---|
| FE-23 | A Content Security Policy is set by the host: no inline script, no `eval`, and an explicit list of allowed hosts. |
| FE-24 | No `dangerouslySetInnerHTML` without a security-lead approved sanitiser and a comment citing the approval. |
| FE-25 | Third-party scripts are bundled from approved packages. None is loaded from a content delivery network at run time. |

### Design, accessibility and content
| ID | Rule |
|---|---|
| FE-26 | Colours, spacing and type come from the design tokens in one package (NFR-UX-07). No hard-coded colour in a component. |
| FE-27 | Meet the accessibility level in the baseline (NFR-UX-01). Use native elements first; every control works by keyboard with a visible focus (NFR-UX-05). |
| FE-28 | Screen text is plain English at about a Year 8 reading level and uses glossary terms (NFR-UX-09). |
| FE-29 | Follow the responsive rules in the Functional Specification 9.7. |
| FE-30 | In a simulation environment, every screen and export carries the "SIMULATED DATA" marker (SIM-PRN-08), switched by a setting. |

### Performance budgets
| ID | Rule |
|---|---|
| FE-31 | Standard pages load within 3 seconds for 95% of requests (NFR-PERF-02). |
| FE-32 | **Proposed** lab budgets, checked in CI: Largest Contentful Paint 2.5 s or less, Interaction to Next Paint 200 ms or less, Cumulative Layout Shift 0.1 or less. |
| FE-33 | **Proposed** bundle budget: the first load ships `<set at G3>` KB compressed or less. Routes are loaded on demand. |

### Tests
| ID | Rule |
|---|---|
| FE-34 | Test behaviour through what the user sees and does, not through component internals. |
| FE-35 | Each feature has: unit tests for hooks and logic, a component test per state in FE-13, an accessibility check, and an end-to-end test for each acceptance criterion. |

## Stop conditions
A task needs a secret in the browser, a direct call to an external system not allowed by IA-01, a new package not on the radar, or showing data the server did not authorise.
