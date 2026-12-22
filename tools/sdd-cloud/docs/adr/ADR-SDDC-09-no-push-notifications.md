# ADR-SDDC-09 — No push notifications: `status` and `watch` in the Claude Code chat

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`. The owner chose option C for spec Q6 on 8 Dec 2026 ("will use Claude Code chat interface").
- **Plan decision:** D9 (changed from option A in draft 1)
- **Requirements driving it:** FR-38, FR-39, FR-41 to FR-44; SC-10; US-03
- **Context:** The owner must learn when a feature reaches a gate, fails, hits a usage limit or has a secret found. Draft 1 proposed email alerts. The owner follows the build in the Claude Code chat, where the coordinator agent already runs commands.
- **Options considered:**
  - **A. Log-based alert policies to a Cloud Monitoring email channel.** Cons: three more kinds of resource (log metrics, alert policies, a channel) and an event topic.
  - **B. The job posts to a chat webhook.** Cons: a webhook secret inside agent jobs.
  - **C. No push notification. Events are bucket objects; `status` lists first what needs action; `watch` prints each event as it arrives, with the next command; the coordinator agent reports them in the chat.**
- **Decision:** C.
- **Consequences:** No Pub/Sub topic, log metric, alert policy or notification channel. Fewer services and less to secure. While the laptop is asleep nobody is told: a failure waits in the bucket until the next `status`. The dispatcher still marks a dead execution `failed` within one interval (FR-38). The $25 budget alert is the owner's own billing setting, outside the module.
- **Reversal:** Add option A later; the events already carry what an alert policy would match.
- **Sources:** spec Q6, FR-44; plan sections 10.1 and 12.
