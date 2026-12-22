# ADR-SDDC-15 — Stage jobs run on Google Cloud Run in Australia; Claude through the Anthropic API

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`. The owner confirmed on 8 Dec 2026 that UST policy allows Google Cloud for build tooling and this repository's content (spec Q4), and chose the Anthropic API (spec Q5).
- **Plan decision:** D15 (added for this record; `AGENTS.md` needs an ADR for every new external service)
- **Requirements driving it:** SC-02, SC-03, SC-08; NFR-05, NFR-06, NFR-10
- **Context:** One 8-core, 16 GB laptop runs up to three features at once; it reached a load of 14, full test runs time out, and features take too long (spec section 1). This is build tooling: the product itself is hosted on Azure (product ADR-001) and does not change.
- **Options considered:**
  - **A. Google Cloud Run jobs in `australia-southeast1`, with Cloud Storage, Artifact Registry, Cloud Build, Secret Manager, Cloud Scheduler and Cloud Logging, set up with Terraform's Google provider (pinned).** Pros: the owner's ask; jobs up to 8 vCPU and 168 hours; pay per use. Cons: a new external service and provider; a Tier 2 pricing region.
  - **B. Azure Container Apps jobs.** Pros: the product's cloud. Cons: not the owner's ask; stays possible later behind the same interfaces (FR-54, T054).
  - **C. A larger local machine or a CI runner.** Cons: does not free the laptop or run while it sleeps.
- **Decision:** A. Claude processes prompts through the Anthropic API, outside Australia, as today. Vertex AI in `australia-southeast1` stays possible through `auth_mode = vertex`.
- **Consequences:** New external service (Google Cloud) and new dependencies (Terraform Google provider, ADR-SDDC-05 libraries). Repository content, including the baseline that names the real client, is stored in Australia. Every resource sets an Australian location; the module checks Google regions itself because `check_residency.py` knows only Azure regions (T013). The owner sets a $25 budget alert on the billing account; it reports spend and does not stop jobs.
- **Reversal:** Build the Azure adapter (T054 notes) behind `ObjectStore`, `JobRunner` and `EventBus`; the CLI and job entrypoint stay.
- **Sources:** spec section 1, Q4, Q5, R8, NFR-05; plan sections 8 and 14; `docs/adr/ADR-001-container-apps-hosting.md`; https://docs.cloud.google.com/run/docs/locations and https://docs.cloud.google.com/run/docs/configuring/task-timeout (read 8 Dec 2026).
