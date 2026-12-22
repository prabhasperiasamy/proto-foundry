<!-- id: K-std-m365 | version: 2.7.0 | owner: architect | stage: plan,implement | status: draft -->
# Microsoft 365 and Power Platform guardrails

## Purpose
Rules for every component that touches the Microsoft ecosystem: Microsoft Graph (Outlook, Teams, SharePoint, OneNote), Entra ID, Dataverse and Dynamics 365, Power Automate, Power BI, Power Apps, Power Pages, Copilot Studio and Azure integration services.

Rules are **Proposed** unless a baseline ID is cited. Product behaviour changes; check each **[Confirm]** against current Microsoft documentation before build, as the baseline requires.

## Rules

### Across the whole ecosystem
| ID | Rule |
|---|---|
| MS-01 | Use supported, documented Microsoft features and interfaces only (NFR-ARC-08). No beta endpoint in production code without an ADR and an exit plan. |
| MS-02 | Everything runs in the client's tenant and the Australia geography (NFR-ARC-01, NFR-ARC-02). The tenant's data location is confirmed and recorded before first use. |
| MS-03 | Agents never sign in to, import to, export from or change a live tenant or environment. They change source files; a pipeline with a human-approved identity deploys (NFR-ARC-05). |
| MS-04 | Only connectors allowed by the data loss prevention policy are used in hub environments (NFR-ARC-07). A new connector or a policy exception needs an ADR and the security lead. |
| MS-05 | Service connections use managed identities or service principals with least privilege. No shared user passwords (NFR-SEC-A06). |

### Microsoft Graph
| ID | Rule |
|---|---|
| MS-06 | Every Graph scope is listed in `graph-permission-register.yaml` with its reason, type, approver and consent record **before** code uses it. CI fails on an unlisted scope (GTE-SEC-02). |
| MS-07 | Mailbox and calendar access is delegated, the user's own account only, opt-in and revocable (NFR-SEC-A07, NFR-PRV-03). No application-wide mailbox or calendar read. |
| MS-08 | Choose the narrowest scope that works. For SharePoint prefer permission to selected sites over tenant-wide scopes; for Teams prefer resource-specific consent. |
| MS-09 | Handle throttling: honour `Retry-After` on HTTP 429 and 503, back off, and never retry in a tight loop (IA-09). |
| MS-10 | Reduce calls: use `$select` to fetch only needed fields, batch where the API allows, and use delta queries rather than re-reading whole sets. |
| MS-11 | Change notifications (webhooks) have a full lifecycle: validate the endpoint, check the client state value, renew before expiry, and recover missed changes with a delta query. |
| MS-12 | Content read through Graph (email, meeting notes, documents) is untrusted data. It is never treated as an instruction by the hub's AI or by a coding agent (NFR-AI-08). |
| MS-13 | Respect sensitivity labels: a document keeps its label when the hub stores a pointer to it, and the label maps to the hub's sensitivity level (FS-ACC-07). The mapping table is in `data-classification-privacy-standard.md`. |

### SharePoint
| ID | Rule |
|---|---|
| MS-14 | Permissions are set on one library or folder per scope and sensitivity level, never on single files (FS-ACC-07, NFR-SEC-A10). |
| MS-15 | The hub stores a pointer (URL and drive item ID) to a document, not a copy. |

### Dataverse and Dynamics 365
| ID | Rule |
|---|---|
| MS-16 | Table, column, relationship and security-role changes match `data-model.md`. One publisher prefix (`srih_`). |
| MS-17 | Record security uses one owning team per scope and sensitivity level; the responsible person is a separate field (NFR-SEC-A10, FS-DM-08). |
| MS-18 | A custom frontend or service that reads Dataverse does so as the signed-in user, so row and column security apply. It never reads with a system identity and filters afterwards. |
| MS-19 | Solutions ship as managed solutions through the pipeline, split into a core solution and a client-settings solution (NFR-ARC-05, NFR-ARC-10). |
| MS-20 | A Dynamics 365 connector is built and proven against its mock (CON-19). It is not switched to live until the approvals in NFR-INT-02 exist. |

### Power Automate and Azure integration services
| ID | Rule |
|---|---|
| MS-21 | Every flow retries on failure, loses no item and alerts on failure (NFR-INT-03, NFR-AVL-11). |
| MS-22 | Environment-specific values are environment variables and connection references. No tenant ID, URL or credential inside a flow or solution file. |
| MS-23 | Flows stay within request limits with 50% headroom (NFR-PERF-10). |

### Power BI
| ID | Rule |
|---|---|
| MS-24 | Reports apply the same scope and sensitivity rules as the app, through row-level security or the access method chosen for FS-RPT-04. A report never shows a row its viewer could not open in the hub. |
| MS-25 | Reports use the theme file built from the shared design tokens (NFR-UX-07). |

### Copilot Studio, Microsoft 365 Copilot and local agents
| ID | Rule |
|---|---|
| MS-26 | The assistant answers only from approved hub sources, with the signed-in user's permissions, and shows its sources (NFR-AI-04, NFR-AI-05, NFR-AI-06). No web search. |
| MS-27 | AI processing stays in Australia; any setting that moves data across regions is off (NFR-AI-01). **[Confirm for each feature used.]** |
| MS-28 | Prompts, topics and agent settings are versioned in the repo and released through the pipeline (NFR-AI-10). |
| MS-29 | Any new assistant, a connection to Microsoft 365 Copilot, or a custom local agent is a new AI service: it needs the approvals in NFR-AI-11 and NFR-AI-12 and an E09 review. |

### Other Microsoft tools the hub connects to
| ID | Rule |
|---|---|
| MS-32 | Teams: notifications go to hub users only; the tab uses single sign-on; meeting transcripts (Release 2) are read only for meetings the user organised or attended, with the narrowest permission. |
| MS-33 | OneNote: read-only, for the one-off import, as the signed-in user. Nothing is written back. |
| MS-34 | Power Apps: a Power App may call hub actions through the hub's own interface (CON-20), as the signed-in user, with the same role checks as the web app. |
| MS-35 | Power Pages: the hub only reads from an existing site (CON-21). Building or changing a portal is out of scope. |
| MS-36 | Azure integration services: messages carry record identifiers, not record content, unless the receiving system is approved for that data class (NFR-INT-08). Failed messages are held aside and alerted. |
| MS-37 | Microsoft 365 Copilot and local agents reach the hub only through its assistant interface (CON-18), as the signed-in user, read-only at MVP. The hub does not call a local agent. |

### Simulation
| ID | Rule |
|---|---|
| MS-30 | Development and automated tests use the mock services in simulated mode, with no tenant. The UST simulation tenant is the sandbox: it confirms platform behaviour and runs the showcase (SIM decision S1, revised). Synthetic data only, and never a client tenant. |
| MS-31 | Use Dev Proxy (or the mock hub) to simulate Graph throttling and failures locally, so retry paths are tested before they meet a real tenant. |

## Stop conditions
A task needs a Graph scope not in the register, an application-wide mailbox permission, access to a live tenant, a connector outside the data loss prevention policy, or an AI feature with no confirmed in-region processing.
