# ADR-SDDC-03 — The lease is a bucket object changed only with generation checks

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`.
- **Plan decision:** D3
- **Requirements driving it:** FR-23 to FR-26; SC-05
- **Context:** A feature must have one writer at a time: the laptop or the cloud. Two writers would fork the branch (plan risk K7). The lease must be atomic to create and safe to change.
- **Options considered:**
  - **A. One object per feature in the state bucket, created only if absent and changed only when its generation number still matches.** Pros: no extra service; atomic create and compare-and-swap are built into Cloud Storage. Cons: the module writes the state rules itself (`lease.py`).
  - **B. A Firestore document.** Cons: one more service, its own residency setting and permissions.
  - **C. A git ref.** Cons: needs a shared git remote (rejected in ADR-SDDC-01).
- **Decision:** A.
- **Consequences:** The lease stays with the cloud until `pull` brings the result back, not just until the job ends (spec R2). A slot is used only while the lease is `running`. One owner and one laptop are assumed (spec A8). A stuck lease is released only by `lease break`, which asks first and logs who did it.
- **Reversal:** Implement the same lease states on option B behind `ObjectStore`.
- **Sources:** spec FR-23 to FR-26, R2, A8; plan section 5.2.
