# ADR-SDDC-06 — Two step jobs, heavy and light, from one image

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`. The owner accepted the sizes for spec Q11 on 8 Dec 2026.
- **Plan decision:** D6
- **Requirements driving it:** FR-07, FR-36; NFR-10
- **Context:** Implement and convergence rounds build and test the product and need CPU and memory. Spec, plan and tasks stages mostly wait for Claude. **Source** (Cloud Run "Execute jobs" page): a single execution can override arguments, environment variables, task count and timeout, but not CPU or memory.
- **Options considered:**
  - **A. A heavy job (`sdd-step`) and a light job (`sdd-step-light`) from the same image.** Pros: light stages cost less; the stage class decides which job runs. Cons: two job definitions to keep in step.
  - **B. One job at the largest size.** Cons: every waiting stage pays for the largest size.
- **Decision:** A, with the sizes the owner accepted: heavy 8 vCPU, 16 GiB, 24-hour timeout; light 2 vCPU, 4 GiB, 6-hour timeout; 3 slots in total, 2 of them heavy.
- **Consequences:** Stage classes live in `sdd-cloud.yaml`, so a change needs no `terraform apply`. Phase 1 records peak memory, because the container's file system is in memory (plan risk K4). The binding limit is likely Claude usage, not CPU.
- **Reversal:** Point both classes at one job.
- **Sources:** spec Q11, R3; plan sections 3 and 10; https://docs.cloud.google.com/run/docs/execute/jobs and https://docs.cloud.google.com/run/docs/container-contract (read 8 Dec 2026).
