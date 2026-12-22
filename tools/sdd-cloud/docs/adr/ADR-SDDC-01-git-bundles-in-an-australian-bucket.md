# ADR-SDDC-01 — Work travels as git bundles and a state archive in a private bucket in Australia

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`. The owner chose option A for spec Q1 on 8 Dec 2026.
- **Plan decision:** D1
- **Requirements driving it:** FR-13 to FR-22; SC-01, SC-05; NFR-05, NFR-07
- **Context:** Each stage runs in a cloud job and its result must come back to the laptop, which stays the single source of truth. The builder never commits, and several files the driver needs are git-ignored (spec R1). Agents may not push (`AGENTS.md`; DLG-001 "not delegated").
- **Options considered:**
  - **A. Git bundles, a state archive and a manifest of SHA-256 hashes in a private Cloud Storage bucket in `australia-southeast1`.** Pros: no GitHub token in the cloud; no agent pushes; the code stays in Australia; `pull` is a fast-forward the laptop controls. Cons: the module owns the transfer code (bundle, archive, manifest, hash checks).
  - **B. Feature branches on GitHub.** Cons: a write token in every job; every intermediate state on GitHub; agents would push.
  - **C. A git repository on a Cloud Storage volume mount.** Cons: no file locking and the last write wins (**Source:** Cloud Storage volume mounts page), so two writers can corrupt it.
- **Decision:** A.
- **Consequences:** Each run uploads and downloads a full bundle (about 26 MiB of packed history today, **Observed** with `git count-objects`). Every object is checked against the manifest; the manifest is written last. Versioning keeps overwritten objects; lifecycle rules bound storage. The bucket holds repository content, including the baseline, which names the real client (spec Q4).
- **Reversal:** Replace the transfer in `gitops.py` and `cli.py` with a git remote. Leases, manifests and the job entrypoint stay.
- **Sources:** spec FR-13 to FR-22, R1, Q1, Q4; plan sections 4 and 5; the Cloud Storage volume mounts page, as cited in plan D1 by the first draft (its address was not recorded; re-checked at T008).
