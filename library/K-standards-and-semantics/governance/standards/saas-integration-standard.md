<!-- id: K-std-saas | version: 2.4.0 | owner: architect | stage: plan | status: draft -->
# SaaS integration standard

## Purpose
Rules for connecting the hub to any pre-hosted software-as-a-service product that is not part of the client's Microsoft 365 tenant.

Rules are **Proposed** unless a baseline ID is cited. No SaaS product is in the MVP baseline (NFR-INT-01).

## Rules

### Before any work starts
| ID | Rule |
|---|---|
| SAAS-01 | A generic SaaS connector is built and proven against a mock (CON-23). A real SaaS product is connected only after approval by Enterprise Architecture, Cyber Security and Information Management, with a cyber risk assessment (NFR-INT-02). The approval record is linked from the integration catalogue. |
| SAAS-02 | The catalogue entry records: the vendor, the hosting and processing region, any sub-processors, the data classes allowed to be sent, the auth method, rate limits and tier, the service level, and the exit plan. |
| SAAS-03 | A product that hosts or processes hub data outside Australia cannot receive it (NFR-ARC-02). If only non-personal, General-class data is sent, the compliance owner records that decision. |
| SAAS-04 | A product that would use hub data to train a model, or that offers AI features on hub data, is treated as an AI service (NFR-AI-02, NFR-AI-03, NFR-AI-11). |

### How it is built
| ID | Rule |
|---|---|
| SAAS-05 | Access is always backend-for-frontend plus connector. The browser never calls a SaaS product and never holds its key (IA-01). |
| SAAS-06 | The connector follows `connector-framework-standard.md`: simulated, sandbox and live modes, the shared error taxonomy, the classification filter and the certification checklist. |
| SAAS-07 | Credentials are the narrowest the vendor offers, held in the key vault, rotated on the vendor's schedule or every `<period set at G3>`, whichever is shorter. |
| SAAS-08 | Inbound webhooks are verified (signature or shared secret), accepted quickly, queued and processed asynchronously. A replayed webhook has no second effect. |
| SAAS-09 | Data received from a SaaS product is untrusted: validate it against the contract, and never let its text act as an instruction to the hub's AI. |
| SAAS-10 | The hub keeps working when the product is down, and says which features are affected (IA-10). |

### Cost and lifecycle
| ID | Rule |
|---|---|
| SAAS-11 | The API tier, call volumes and their cost are in `licence-consumption-register.yaml` before build (NFR-LIC-02). |
| SAAS-12 | The vendor's API version and deprecation dates are recorded; a deprecated version is replaced before end of support (NFR-SEC-S10). |
| SAAS-13 | The exit plan is tested once: the client can export its data in an open format (NFR-DAT-11). |

## Stop conditions
A task needs a SaaS product with no approval record, no residency record, or a browser-side key.
