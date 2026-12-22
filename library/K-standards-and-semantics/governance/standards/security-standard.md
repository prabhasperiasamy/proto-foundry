<!-- id: K-std-security | version: 2.7.0 | owner: security-lead | stage: plan,implement,review | status: draft -->
# Security standard

## Purpose
The security rules for all custom code and configuration: secure coding, identity and access, secrets, supply chain, threat modelling and audit logging.

Rules are **Proposed** unless a baseline ID is cited. The client's cyber requirements and risk assessment (NFR-SEC-S01) take priority where they are stricter.

## Rules

### Secure coding
| ID | Rule |
|---|---|
| SC-01 | Custom web code is built and reviewed against the OWASP Application Security Verification Standard at level `<set by the security lead>`, and custom APIs against the OWASP API Security Top 10. |
| SC-02 | Validate all input at each trust boundary; encode all output for where it is shown. |
| SC-03 | Authorisation is checked on the server for every request, for the object and for the action (FS-ACC-01 to FS-ACC-04). A hidden button is not a control. |
| SC-04 | No custom cryptography, password handling or token format. Use the identity platform and platform encryption (NFR-SEC-D01). |
| SC-05 | Errors shown to users reveal no stack trace, query, path or internal ID. |
| SC-06 | Text from emails, notes, documents, SaaS payloads and feeds is untrusted data. It is never executed, never rendered as HTML unsanitised, and never obeyed as an instruction (NFR-AI-08). |

### Identity and access
| ID | Rule |
|---|---|
| SC-07 | Sign-in is Entra ID single sign-on with multi-factor authentication by Conditional Access (NFR-SEC-A01, NFR-SEC-A02). |
| SC-08 | Each component has its own app registration with the fewest permissions. Every permission is in `graph-permission-register.yaml`. |
| SC-09 | Access is granted through Entra ID groups tied to joiner, mover and leaver processes (NFR-SEC-A04). No access granted to a named user in code or config. |
| SC-10 | Access combines role, action, scope and sensitivity (FS section 4). Each rule has a test proving the allowed case and the refused case. |
| SC-11 | Separation of duties holds in code: an author cannot approve their own draft; administrators and UST support have no standing access to restricted records (NFR-SEC-A03, FS-ACC-10). |
| SC-12 | Privileged access is just-in-time, time-limited, approved and logged through the client's tooling (NFR-SEC-A05). |
| SC-12a | Groups, access reviews, sign-in rules and privileged access are managed with the identity and governance features of the Microsoft 365 licence the client holds (E5 or E7), not with separate tooling (NFR-SEC-A13). The design names each feature and the licence it needs; nobody assumes a feature is licensed. |

### Secrets and keys
| ID | Rule |
|---|---|
| SC-13 | Secrets live in the key vault and are read through a managed identity. Never in code, config, pipelines, logs, tests, fixtures or examples (NFR-SEC-A06). |
| SC-14 | The browser holds no secret of any kind (GTE-SEC-01). |
| SC-15 | Keys are managed by the client-approved method (NFR-SEC-D02). Rotation is automated and tested. |
| SC-16 | A suspected leak is an incident: stop, do not copy the value, follow prompt G08. |

### Supply chain
| ID | Rule |
|---|---|
| SC-17 | Only packages on the technology radar, at pinned versions with a lock file. A new package needs a licence and vulnerability check, then an ADR. |
| SC-18 | The pipeline produces a software bill of materials for each release and fails on a known High or Critical vulnerability with a fix available. |
| SC-19 | Code scanning, secret scanning with push protection, dependency review and infrastructure-as-code scanning are required checks on every pull request (NFR-SEC-S05). |
| SC-20 | Build pipelines use pinned actions and least-privilege tokens; a pipeline identity can deploy only what a person approved. |
| SC-21 | Components stay on supported versions (NFR-SEC-S10). |
| SC-22 | Licences are on the allow list kept by the tech lead. A package with no licence is not used. |

### Threat modelling
| ID | Rule |
|---|---|
| SC-23 | Each feature with a new data flow, trust boundary, permission or AI behaviour has a threat model (template D04) at G3: STRIDE for security threats and LINDDUN for privacy threats. |
| SC-24 | The model covers the AI assistant, capture flows, admin access (NFR-SEC-S03) and every connector, and each threat has a control and a test. |
| SC-25 | Features with in-product AI are also checked against the OWASP Top 10 for LLM applications (review E09). |

### Audit logging
| ID | Rule |
|---|---|
| SC-26 | Log the events in NFR-SEC-L01: sign-in, record access, change, export, permission change, admin action, AI query and integration failure. |
| SC-27 | A log entry says who, what, which record, when and the outcome, with the correlation ID. It holds no secret, token, message body or opinion field. |
| SC-28 | Logs go to the client's security monitoring tool (NFR-SEC-L02) and cannot be changed by any hub role (NFR-DAT-02). |
| SC-29 | Alerts fire for mass export, repeated access denials, privilege elevation, admin access to restricted records and AI permission-test failures (NFR-SEC-L03). |

### Assurance
| ID | Rule |
|---|---|
| SC-30 | Controls are mapped to the framework the client evidences (NFR-SEC-S06). The mapping is a table in the security pack, kept by people. |
| SC-31 | An independent penetration test is done before go-live and each release; no High finding stays open (NFR-SEC-S04). |

## Stop conditions
A task needs a secret outside the vault, a permission not in the register, an access check moved to the client, or a scan or test weakened to pass.
