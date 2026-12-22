<!-- id: K-std-data-class | version: 2.4.0 | owner: compliance-owner | stage: specify,plan,implement | status: draft -->
# Data classification and privacy standard

## Purpose
Name the data classes the hub handles, say how each is treated on every surface, and set the privacy rules for information about people.

Rules are **Proposed** unless a baseline ID is cited. The class names below are a starting point; the client's own levels replace them as settings (NFR-SEC-D03).

## Two labels on every record

| Label | Meaning | Source |
|---|---|---|
| **Scope** | The ring-fence a record belongs to. Users see only scopes they are members of | FS-ACC-03 |
| **Sensitivity** | General, Sensitive, Ministerial – restricted (default setting) | FS-ACC-04 |

## Data classes used in code and contracts

Every field in the canonical model and every contract carries one of these as `x-data-class`.

| Class | What it covers | Examples from the data model |
|---|---|---|
| `public` | Already published | Organisation name, published policy title |
| `general` | Ordinary business information | Interaction subject, commitment title, topic |
| `general-personal` | Work details of a person | Name, position title, work email, work phone |
| `opinion` | An assessment of, or view about, a named person | Sentiment, relationship comment, stakeholder views, notes |
| `sensitive` | Politically or commercially sensitive content | State of play on an issue, draft position, risk description |
| `restricted` | Ministerial – restricted, or ring-fenced | Any record at the top sensitivity level or in a ring-fenced scope |
| `security` | Audit, access and security logs | "Who saw what" records |
| `prohibited` | Must never enter the hub | Government or financial identifiers, health records, personal contact details (FS-DM-07); customer, premises, metering and life-support data (`REG-009`) |

## Handling by class

| Class | Shown in UI | In logs and telemetry | Sent to a connector target | In AI answers | In test data |
|---|---|---|---|---|---|
| `public`, `general` | Yes, within scope | Record ID only | If the catalogue allows | Within the user's access | Synthetic |
| `general-personal` | Yes, within scope | Never | If the catalogue allows | Within the user's access | Synthetic, invented people only |
| `opinion` | Only with the column profile; masked otherwise | Never | No, unless the compliance owner approves the target | Only to users with the column profile | Synthetic, professional language |
| `sensitive` | Within scope and clearance | Never | If the catalogue allows | Within the user's access, with sources | Synthetic |
| `restricted` | Cleared users only; not findable by any route otherwise | Access is logged; content never | No | Cleared users only | Synthetic |
| `security` | Compliance reviewers | — | Security monitoring tool only | Never | Synthetic |
| `prohibited` | Never stored | Never | Never | Never | Never generated (SYN-SAF-09) |

## Rules

### Classification
| ID | Rule |
|---|---|
| DC-01 | Every record and document carries a scope and a sensitivity level from creation (NFR-SEC-D03). |
| DC-02 | A new field is classified (template D06) and approved before it is added to a model, a contract or a screen. |
| DC-03 | The class travels with the field: canonical model, contract (`x-data-class`), mapping spec, warehouse column and report. |
| DC-04 | Purview sensitivity labels map one-to-one to the hub's sensitivity levels. The mapping table is a setting, signed by the compliance owner. |
| DC-05 | One access rule applies on every surface: screens, search, documents, reports, exports, notifications and AI (FS section 4). A feature that adds a surface adds it to the ring-fencing test pack. |

### Privacy
| ID | Rule |
|---|---|
| DC-06 | Hold only work-related information about individuals (NFR-PRV-02). A field for anything else is refused at design. |
| DC-07 | Mailbox and calendar access is opt-in, own account only, and stops at once on opt-out (NFR-PRV-03). |
| DC-08 | Opinion fields are column-secured and every read is logged (NFR-PRV-04). They never appear in notifications, feed previews, exports to roles without the profile, or logs. |
| DC-09 | Any feature that scores, ranks, profiles or records opinion about a person is flagged in its spec as **automated-decision relevant** and has an assessment (template D12) before G3 (`REG-004`). This covers priority score, sentiment, heat map and AI suggestions. |
| DC-10 | A person's records can be found, corrected and exported on request (NFR-PRV-05). New tables are added to that procedure. |
| DC-11 | Users see the notice saying what is captured and why (NFR-PRV-06). A feature that captures something new updates the notice. |
| DC-12 | AI suggestions about people are suggestions: a person confirms before anything is saved or acted on, and the suggestion log records the decision (FS section 6.15). |

### Residency and disclosure
| ID | Rule |
|---|---|
| DC-13 | All hub data and AI processing stay in Australia (NFR-ARC-02, NFR-AI-01). Each service, SaaS product and model records its processing location. |
| DC-14 | Sending personal information to any party outside the client is a disclosure: it needs a named legal basis, the compliance owner's approval and a log entry. The system sends nothing outside the business on its own. |
| DC-15 | Client data is never used to train an AI model (NFR-AI-03). |

### Retention
| ID | Rule |
|---|---|
| DC-16 | Retention, hold and disposal follow the client's records rules (NFR-DAT-03 to NFR-DAT-05). AI question and answer text is kept 90 days unless saved as a briefing (NFR-AI-13). |
| DC-17 | Agent prompts, hand-off notes, gate packs and agent memory hold no product data of any class above `public` (guardrail GR-S2). |

## Stop conditions
A field has no class, a task would store `prohibited` data, a new surface is not covered by the access rules, or a disclosure has no approved basis.
