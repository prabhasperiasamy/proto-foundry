# ADR-SDDC-11 — Terraform state in a Cloud Storage backend in Australia

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`.
- **Plan decision:** D11
- **Requirements driving it:** FR-06, FR-09, FR-12; SC-06; NFR-05
- **Context:** Terraform keeps a record of what it created. A lost laptop must not lose that record. The state must hold no secret value.
- **Options considered:**
  - **A. A Cloud Storage backend bucket in Australia, created once by the owner by hand, with versioning.** Pros: survives the laptop; locking built in. Cons: one manual step before the first apply.
  - **B. A local state file on the laptop.** Cons: lost with the laptop; no locking.
- **Decision:** A.
- **Consequences:** The backend bucket is separate from the state bucket (it cannot hold itself). The owner's variables file (project and billing values, spec Q3) stays out of git (T014). The final checks scan the state with gitleaks (T058).
- **Reversal:** `terraform init -migrate-state` to a local file.
- **Sources:** spec FR-12, SC-06, Q3; plan section 10.3.
