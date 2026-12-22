<!-- id: F16 | version: 2.1.0 | owner: delivery-lead | stage: release | status: draft -->
# Audit and evidence summary — `governance/packs/<release>/audit-summary.md`

Prepared by the agent from records that already exist. It never fills a gap, and never back-fills an approval.

1. **Scope** — release, features, baseline versions and hashes
2. **Versions in force** — Spec Kit, agent and model, prompt registry version, constitution version
3. **Gate record** — `Gate | Approver | Date | Approval record | Still valid (check_gate.py)`
4. **Reviews** — `Review | Verdict | Open Critical / High`
5. **Checks** — `Check | Result (passed / failed / not run) | Evidence`
6. **Exceptions** — waivers (with expiry), change requests, stop notes, incidents
7. **Missing evidence** — anything expected and not found
8. **Redaction** — what was removed (secrets, personal data) and why

Rules: copy results from the source record, do not restate them; mark anything you inferred as `Inferred`; keep records only as long as the retention policy allows.
