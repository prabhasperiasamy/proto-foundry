# ADR-SDDC-13 — One audit file per execution, merged when read

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`.
- **Plan decision:** D13
- **Requirements driving it:** FR-21; SC-04
- **Context:** The driver appends audit events to `.sdd/audit.jsonl` under a lock that works only inside one process. Jobs run in other processes on other machines, and a Cloud Storage object cannot be appended to safely.
- **Options considered:**
  - **A. Each execution writes its own file (`SDD_AUDIT_FILE`, driver adapter A1); `pull` stores it under `.sdd/audit.d/`; `sdd-cloud audit` merges all files by time when read.** Pros: no write conflicts; the local `.sdd/audit.jsonl` is never rewritten. Cons: two places to read.
  - **B. Append every event to one shared object.** Cons: no safe append; lost events under concurrent jobs.
- **Decision:** A.
- **Consequences:** A small change in the driver's `audit()` (plan section 9, A1) behind an environment variable; the laptop behaves as today when it is unset.
- **Reversal:** Append each per-execution file to `.sdd/audit.jsonl` during `pull`.
- **Sources:** spec FR-21; plan section 9 (A1).
