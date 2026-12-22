# ADR-SDDC-05 — Google's pinned Python client libraries, imported in one file

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`.
- **Plan decision:** D5
- **Requirements driving it:** FR-54; NFR-12, NFR-13
- **Context:** The CLI, the dispatcher and the job call Cloud Storage, Cloud Run and Cloud Logging. New dependencies need a record (`AGENTS.md`). The cloud layer must stay thin so an Azure adapter can be added later (FR-54).
- **Options considered:**
  - **A. Google's Python client libraries for Storage, Run and Logging, pinned in the launcher's inline metadata, imported only in `backends/gcp.py`.** Pros: typed calls, generation preconditions and retries built in. Cons: new dependencies to pin and update.
  - **B. The `gcloud` command line from a subprocess.** Cons: large in the image, and it puts a powerful tool on the agent's path.
  - **C. Plain REST calls with the standard library.** Cons: more code for the pair developer to read and keep (signing, retries, paging).
- **Decision:** A.
- **Consequences:** The libraries live in the launcher's own virtual environment, never on the agent's `PATH`. Exact package names, versions and licences are fixed and recorded at T019. No other file imports a Google library.
- **Reversal:** Replace `backends/gcp.py`; nothing else changes.
- **Sources:** spec FR-54, NFR-13; plan sections 2, 3 and 11.
