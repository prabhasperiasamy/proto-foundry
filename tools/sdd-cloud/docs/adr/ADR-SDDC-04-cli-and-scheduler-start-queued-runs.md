# ADR-SDDC-04 — Queued runs start from the CLI and a Cloud Scheduler interval

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`.
- **Plan decision:** D4
- **Requirements driving it:** FR-36 to FR-38; NFR-02, NFR-08; US-04
- **Context:** Queued work must start when a slot frees, even with the laptop asleep. Agent jobs must not hold the right to start jobs (least privilege, NFR-02).
- **Options considered:**
  - **A. A dispatcher job, run by the CLI when it queues work and by Cloud Scheduler every `dispatch_interval`.** Pros: simple; agent jobs cannot start jobs; one place for slot rules. Cons: queued work waits up to one interval.
  - **B. Events through Eventarc and Workflows.** Pros: reacts at once. Cons: two more services to set up, secure and keep in Australia.
  - **C. Each job starts the next.** Cons: every agent job would need the right to start jobs.
- **Decision:** A.
- **Consequences:** The dispatcher does not read feature dependencies; they stay with the driver, and `sdd-cloud run --ready` queues the features a local merge has made ready (spec FR-56, R16). One dispatcher at a time (a lock object). The dispatcher also finds executions that died without a result (FR-38). Many short dispatcher runs a day (plan cost item 7); a longer interval costs less and starts work later.
- **Reversal:** Add an event trigger that runs the same dispatcher; its logic does not change.
- **Sources:** spec FR-36 to FR-38, NFR-02; plan sections 7.1 and 12; https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule (read 8 Dec 2026).
