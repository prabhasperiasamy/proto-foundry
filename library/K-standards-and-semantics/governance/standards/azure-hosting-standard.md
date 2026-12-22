<!-- id: K-std-azure | version: 2.7.0 | owner: architect | stage: plan,implement | status: draft -->
# Azure hosting standard

## Purpose
Rules for hosting the custom components (web app, backend-for-frontend, background service, connectors) on Azure, inside the client's own environment. The choice of Azure service for each component is an architecture decision record (NFR open item N19); these rules hold whichever is chosen.

Rules are **Proposed** unless a baseline ID is cited.

## Rules

### Where things run
| ID | Rule |
|---|---|
| AZ-01 | Custom components run in an Azure subscription that belongs to the client's own Entra ID tenant (decision D11, NFR-ARC-01). Nothing the hub owns runs or stores data anywhere else. |
| AZ-02 | Every resource is in an Australian region: `australiaeast`, `australiasoutheast`, `australiacentral` or `australiacentral2` (NFR-ARC-02). The recovery region is also in Australia (NFR-AVL-12). An allowed-locations policy on the subscription enforces this; the write hook and `check_residency.py` are the earlier layers. |
| AZ-03 | AI services use a regional deployment. A deployment type that can process data across regions is not used (NFR-AI-01). |
| AZ-04 | Each environment (Development, Test, UAT, Production) has its own resources; nothing is shared between Production and the others (NFR-ARC-04). The simulation environments are in UST's subscription, never the client's. |

### Identity and secrets
| ID | Rule |
|---|---|
| AZ-05 | Components sign in to other Azure and Microsoft services with a managed identity. No client secret, key or connection string in configuration (NFR-SEC-A06). |
| AZ-06 | Secrets that cannot be avoided (a vendor key, a webhook secret) live in a key vault, read through the managed identity, and are rotated. |
| AZ-07 | Access to the subscription for people is through Entra ID groups and just-in-time elevation, using the client's licensed identity features (NFR-SEC-A05, NFR-SEC-A13). UST support has no standing access (FS-ACC-10). |

### Network
| ID | Rule |
|---|---|
| AZ-08 | One published entry point serves the web app and the backend-for-frontend. No other custom component is reachable from the internet (NFR-SEC-N01). |
| AZ-09 | Network rules deny by default and allow only the routes the design lists (NFR-SEC-N02). Traffic between components, the key vault and Microsoft services uses private or service-restricted routes where the platform offers them. |
| AZ-10 | The entry point enforces TLS 1.2 or higher and serves the content security policy (NFR-SEC-D01, NFR-SEC-D08). |

### Build and release
| ID | Rule |
|---|---|
| AZ-11 | Infrastructure is code (Bicep), in `infra/`, reviewed like any other change. Nobody creates or changes a resource by hand; agents never apply infrastructure. |
| AZ-12 | Custom components ship as versioned build artefacts through the same pipeline as the Power Platform solutions. The same artefact version is deployed to each environment (NFR-ARC-05). |
| AZ-13 | A pipeline identity can deploy only what a person approved, to one environment. |
| AZ-14 | No mock service, seed data or simulation code is in any artefact deployed to a client (NFR-INT-10). |

### Running it
| ID | Rule |
|---|---|
| AZ-15 | Every resource is tagged: owner, environment, cost centre, feature, and core or client (FO-12). |
| AZ-16 | Each environment has a monthly budget with alerts at 70% and 90% (NFR-LIC-04). Non-production environments scale down or stop outside working hours. |
| AZ-17 | Logs, metrics and traces stay in an Australian region in the client's subscription, and security events are sent to the client's security monitoring tool (NFR-SEC-L02). |
| AZ-18 | Each component has a health endpoint, and its recovery is tested against the recovery time objective (NFR-AVL-04, NFR-AVL-12). |

## Stop conditions
A task needs a resource outside Australia, a secret in configuration, a component reachable from the internet that the design does not list, or a change applied by hand.
