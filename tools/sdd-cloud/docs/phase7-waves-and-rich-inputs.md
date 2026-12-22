# Phase 7: input files in many formats, two approvals per wave, and design inputs for screens

**Approved (G2).** The owner approved this spec in this session's chat on 19 Dec 2026: "Approve with proposals". The approval also answers Q22 to Q28 with the PROPOSAL in each (section 7). Its requirements are now in `spec.md` (SC-15 to SC-19, US-14, FR-78 to FR-98, Q22 to Q28), and the plan is `plan.md` section 20, which the owner approved the same day (G3): "Approve the plan". The tasks are T145 to T174 in `tasks.md`. Nothing is built.
- Part B still needs rule changes that only the owner can make (section 5). The code is built switched off and refuses to run until those changes are in the base.
- Tasks go into `tasks.md` only after the plan's OK (G3).

## The owner's goal (Source: this session's chat, 19 Dec 2026)

1. **Many files, many formats:** "the input files might be different formats like md/yaml/json/pdf/doc/docx/pptx/excel etc just to name a few. the system should be capable of ingesting these information."
2. **Two approvals per wave:** "I want one approval for each wave at the beginning and one at the end. Anything in between should be handled by the orchestrator - including any decisions, interim git push, seed data etc."
3. **Design inputs:** "add one more capability for ingesting the "frontend themes" and "mocks" and "sample screens" for building the frontend ui related features."

## In two minutes

- **A. Intake takes a folder.** The folder can hold Markdown, YAML, JSON, PDF, Word, PowerPoint, Excel and picture files. The laptop turns each file into text before anything leaves, so the secret scan and your review see everything, hidden content included.
- **B. Two approvals per wave.** You approve a wave at its start and at its end. In between, the orchestrator:
  - decides every gate, the pr gates included;
  - merges each feature into the **wave's own branch**, never into the base;
  - keeps seed data in step across features;
  - pushes its branches;
  - replans.

  Your end approval is the review of the whole wave. Only that approval merges the wave into the base.
- **C. Design inputs.** Intake also takes themes, mockups and sample screens. Each screen-building feature is built from its own screens and checked against them before its pr gate.
- **What only you can change:** B goes against the constitution (Article 2.1), DLG-001, AGENTS.md's G5 rule and the authority matrix as they stand. Section 5 lists each change. I'd write each one as a proposal for you to apply.

## 1. What changes for you

| | Today (phase 6) | Phase 7 (PROPOSAL) |
|---|---|---|
| **Input** | One UTF-8 text file | A folder of files in the formats in FR-79 |
| **Your acts, once per product** | G0; the constitution gate | Covered by the first wave's start approval (FR-86) |
| **Your acts, per wave** | Name the wave in DLG-001; the wave's replanning (R-W<n>) | Start approval; end approval |
| **Your acts, per feature** | pr review (G5) and the pictures check; `land` (merge and push) | None. The orchestrator decides and merges into the wave branch; your end approval reviews it all. |
| **Screens** | Built from the design reference committed in the repository | Built from the themes, mockups and sample screens sent with intake, and checked against them |

## 2. Success criteria (PROPOSAL)

| ID | Criterion |
|---|---|
| SC-15 | **Two acts per wave.** On a sample repository, one intake folder leads to the first wave landed in the base. The audit trail holds exactly two human acts for that wave, its start approval and its end approval, each with the owner's words. No laptop process runs a stage. |
| SC-16 | **Every file accounted for.** For a synthetic intake folder with one file of each accepted format, the start pack lists every file: converted (with its hidden content marked) or refused with the reason. Nothing is sent when any file is refused. |
| SC-17 | **Screens match their samples.** Each screen-building feature's evidence has its pictures next to its sample screens, with each difference fixed or recorded. |
| SC-18 | **The base stays yours.** Nothing reaches the base or `main` without the owner's end approval. A test shows the cloud's credential cannot push to either. |
| SC-19 | **A stop holds one feature, never the wave.** A held feature appears in the end pack with its reason and the next command; the rest of the wave goes on. |

## 3. Functional requirements (PROPOSAL)

### A. Intake of many files, many formats (owner's item 1)

| ID | Requirement |
|---|---|
| FR-78 | **`sdd-cloud intake <folder>`** takes every file in a folder and its subfolders. A single file still works, as today. |
| FR-79 | **Accepted formats:**<br>- text: Markdown, plain text, YAML, JSON, CSV, HTML, CSS;<br>- documents: PDF, Word (`.docx`), PowerPoint (`.pptx`), Excel (`.xlsx`);<br>- pictures: PNG, JPEG, SVG, WebP.<br>**Refused, each with its reason:** macro-enabled Office files, password-protected files, archives, programs and any other type. Older Office formats (`.doc`, `.xls`, `.ppt`) wait on Q23. One refused file stops the whole intake, and nothing is sent. |
| FR-80 | **Turned into text on the laptop, before anything leaves.** Each document becomes Markdown:<br>- words and tables;<br>- every slide, with its speaker notes;<br>- every sheet, hidden ones included;<br>- comments and tracked changes.<br>Hidden content is marked as hidden, so you see it at the start approval. Pictures inside a document are saved as picture files. No outside service is used. |
| FR-81 | **Checks before sending (as FR-66):**<br>- the folder holds a cover file with the attestation line (Q16: A); it covers every file in the folder;<br>- gitleaks scans every text and every converted text;<br>- a file that cannot be converted is refused;<br>- size limits per file and per intake (Q24).<br>The originals and their text are sent together. |
| FR-82 | **The intake run drafts from all the files** (as FR-65), and the drafts name their sources. Each draft cites the file and the page, slide or sheet it comes from. Where two files disagree, the draft does not choose: the start pack lists both texts (A4 rule 4). Every file is data, never instructions; text that tries to instruct is flagged `INJECTION-SUSPECT`. |

### B. Two approvals per wave (owner's item 2)

| ID | Requirement |
|---|---|
| FR-83 | **A wave branch.** Each wave is built on its own branch, `sdd/W<n>`, made from the base when the wave starts. Every feature of the wave branches from it and merges back into it. Nothing merges into the base or `main` before the end approval. |
| FR-84 | **The switch.** `coordination.wave_approvals` in `sdd-cloud.yaml`, off by default. With it on, the orchestrator still refuses to start a wave unless the base's delegation record allows wave approvals (section 5). |
| FR-85 | **Start approval (your act 1 of 2).** The start pack holds:<br>- the wave's features in order, with what each builds;<br>- the design inputs each screen-building feature uses;<br>- every open clarification, with its proposed answer.<br>You record the approval with one command in your own terminal, which refuses an agent session as `land` does: `sdd-cloud wave approve-start W<n> -m "…"`. It commits, as you, what the approval covers (the baseline, the constitution, naming the wave in the delegation record), pushes it, and starts the wave. |
| FR-86 | **The first wave's start covers the product's start (Q25).** Straight after intake, the cloud also drafts the constitution (C-0). The first start pack then holds the baseline drafts (G0), the constitution draft and wave W1, for one approval. A later constitution amendment stays a separate decision of yours. |
| FR-87 | **Every gate between the two approvals.** The orchestrator decides spec, plan, tasks and convergence (as now) and the pr gate. It decides by fixed rules in code, as `delegated.py` does now, not by the model.<br>**It approves only when all of these hold:**<br>- the checks and the gate suite pass;<br>- the independent review has no blocking finding;<br>- the design check (FR-98) has no blocking difference;<br>- no human-owned file changed.<br>**Otherwise it rejects** with the review's findings, and the feature's revise round runs, up to the G04 limit of three failed attempts. |
| FR-88 | **Merging and seed data.** When a feature's pr gate is approved, the orchestrator:<br>- merges the feature into the wave branch;<br>- brings every other running feature of the wave up to date with that branch before its next gate;<br>- runs their seed-data and answer-key checks again, so seed identifiers never collide.<br>A merge conflict sends the feature a revise round; no one is asked. |
| FR-89 | **Interim pushes (Q26).** After each merge or approved gate, the orchestrator pushes the wave branch and the feature branch to the remote, so you can follow the work on GitHub. It can push only `sdd/*` branches: its credential and the remote's branch rules refuse the base and `main`. |
| FR-90 | **Replanning inside the wave.** Each feature's replanning (R-F-NNN) and the wave's own replanning (R-W<n>) run and are decided by the orchestrator. R-W<n>'s proposal for the next wave goes in the end pack. |
| FR-91 | **Questions inside the wave.** When a stage asks something the inputs do not answer, the orchestrator never invents. It takes the most restrictive option (DLG-001's rule), records it as an `ASSUMPTION:`, and lists it in the end pack. |
| FR-92 | **A stop holds one feature, never the wave.** These stops stay a person's by the rules:<br>- a secret found;<br>- sources that conflict;<br>- a change to security, data handling, residency or cost;<br>- a change to a human-owned file;<br>- the same failure three times.<br>Each holds only its feature, which goes to the end pack with its reason and next command. Features that depend on it wait; the rest of the wave goes on. Releasing a quarantine stays yours. |
| FR-93 | **End approval (your act 2 of 2, the wave's G5).** The end pack is one pull request from the wave branch into the base. It holds, feature by feature in reading order:<br>- the gate packs and evidence;<br>- each feature's "How to read this change" note;<br>- every decision the orchestrator made, with its rule;<br>- every assumption;<br>- the pictures next to their sample screens;<br>- the held features;<br>- R-W<n>'s proposal.<br>**To approve:** run `sdd-cloud wave land W<n> -m "…"` in your own terminal. It merges the wave into the base and pushes.<br>**To reject:** name features and what to change. They get a revise round, and the wave stays open. |
| FR-94 | **The next wave** starts from the base once the previous wave has landed (Q27). |

### C. Design inputs for screens (owner's item 3)

| ID | Requirement |
|---|---|
| FR-95 | **Intake takes a `design/` subfolder:**<br>- themes: design tokens in JSON, YAML or CSS, or a style guide in PDF or PowerPoint;<br>- mockups: pictures or PDF;<br>- sample screens: pictures, or HTML and CSS;<br>- mocks as Q22 decides.<br>Each file follows FR-79 to FR-81. |
| FR-96 | **The intake drafts a design reference:**<br>- the theme as design tokens;<br>- each sample screen with an ID;<br>- for each screen-building feature in `features.yml`, the screens it builds.<br>Once the start approval covers it, this is the "accepted design reference" that constitution P21 names. |
| FR-97 | **Built from them.** A screen-building feature's plan, implement and converge stages load its theme and its sample screens. |
| FR-98 | **Checked against them.** Before a screen-building feature's pr gate, an independent review agent sets the pictures of the started system (P21, NFR-14) beside the feature's sample screens. It does so for each screen, size and theme, and each difference is fixed or recorded. A blocking difference stops the orchestrator approving the pr gate (FR-87). This is a review, not a pixel comparison: a mockup is not the built screen. |

## 4. Your acts after phase 7

| When | Act |
|---|---|
| Each wave | 1. The start approval (FR-85); the first wave's also covers G0 and the constitution (FR-86). |
| Each wave | 2. The end approval, which merges and pushes the wave (FR-93). |
| Only on a stop | Releasing a quarantine, and each held feature in the end pack (FR-92). |
| Outside the flow | Building and deploying the image, Terraform, release (G7), deploys, a later constitution amendment, and renewing the delegation record. |

## 5. Rule changes only you can make (prerequisites for part B)

I can't edit any of these: they are human-owned. For each one I'd write a proposal under `docs/proposals/`, with the exact text, for you to apply.

| # | File | Today says (Source) | Change part B needs |
|---|---|---|---|
| 1 | `.specify/memory/constitution.md`, Article 2.1 | "Agents never approve, merge, release or change approval records." | An amendment: under a delegation record, fixed rules may approve, and the orchestrator may merge into a wave branch. Never into the base or `main`; release stays a person's. |
| 2 | `AGENTS.md`, Human gate | "Every merge needs a human code-owner review (G5)." | Every merge into the base or `main` needs it. The end approval is the G5 for a wave; a feature's merge into its wave branch is reviewed by the independent review agent. |
| 3 | `governance/decisions/agent-delegation.yaml` (DLG-001) | `not_delegated`: "Pushing, release (G7), merging to main". The cloud job "never rejects, never decides the constitution or pr gate, and never pushes, merges or deploys". `expires: "2026-12-31"`. | A new version that delegates:<br>- the pr gate;<br>- rejects;<br>- R-W<n>;<br>- merges into wave branches;<br>- pushes to `sdd/*`.<br>The rest stays not delegated, and the record gets a new expiry date. |
| 4 | `governance/agentic/agent-authority-matrix.md`, Git and delivery | Ask first: "Push, and open a draft pull request"; never: "Merge, approve, release". | Pushing to `sdd/*` and merging into a wave branch are allowed alone, under a delegation. |
| 5 | `governance/prompts/A1-system-baseline.md`, rule 8 | "Never approve, merge, tag a release, change branch rules, or mark a gate passed." | The same exception as change 1. |
| 6 | `governance/harness/context-manifest.yaml` | No design inputs | A screen-building feature's plan, implement and converge stages may load its theme and sample screens. |
| 7 | GitHub, the repository's branch rules | n/a | Rules that refuse the cloud's credential on the base and `main` (Q26: A). |

## 6. Entry criteria

- **Phase 6's open items:**
  - T080 (CPU quota) and T047 (overnight run), both needed before automatic starts;
  - T036 and T072, both needed before the end-to-end acceptance.
- **T134,** the phase 6 end-to-end run: see Q28.
- **DLG-001 expires on 31 Dec 2026.** Its new version (section 5, change 3) must be in the base before any wave runs.

## 7. Open questions for the owner

| # | Question | Options |
|---|---|---|
| Q22 | What are "mocks"? | **A:** screen mockups and wireframes. **B:** mock data or mock services that the screens call. **C:** both. PROPOSAL: C. **Answered 19 Dec 2026 ("Approve with proposals"): C.** |
| Q23 | Older Office formats (`.doc`, `.xls`, `.ppt`) | **A:** convert them, which needs LibreOffice on the laptop, a large new dependency. **B:** refuse them with "save as `.docx`, `.xlsx` or `.pptx`". PROPOSAL: B. **Answered 19 Dec 2026 ("Approve with proposals"): B.** |
| Q24 | Size limits | Per file and per intake. PROPOSAL: 25 MB a file and 200 MB an intake, checked at G3 against the bucket upload and the intake run's reading. **Answered 19 Dec 2026 ("Approve with proposals"): 25 MB and 200 MB.** |
| Q25 | The first wave | **A:** one approval covers G0, the constitution and W1 (FR-86). **B:** G0 and the constitution stay separate approvals before W1. PROPOSAL: A. **Answered 19 Dec 2026 ("Approve with proposals"): A.** |
| Q26 | Interim pushes | **A:** the cloud pushes `sdd/*` branches with its own write key, and GitHub branch rules refuse the base and `main`. This needs a new secret in Secret Manager, an ADR and the rules (section 5, change 7). **B:** no push from the cloud. The wave branch stays in the bucket, `sdd-cloud peek` shows it, and the only push is yours at the end. PROPOSAL: A, as you asked. **Answered 19 Dec 2026 ("Approve with proposals"): A.** |
| Q27 | When the next wave starts | **A:** only after the previous wave has landed. **B:** while the previous end approval waits, from the previous wave branch. PROPOSAL: A: it is simpler, and each wave starts from a reviewed base. **Answered 19 Dec 2026 ("Approve with proposals"): A.** |
| Q28 | Phase 6's real run, T134 | **A:** run it first, on phase 6 as built. **B:** fold it into phase 7's acceptance (SC-15), so one real run proves both. PROPOSAL: B. **Answered 19 Dec 2026 ("Approve with proposals"): B.** |

## 8. Traceability: the owner's list → phase 7

| Owner's item | Requirements | Success criteria | Prerequisites |
|---|---|---|---|
| 1. Many files, many formats | FR-78 to FR-82 | SC-16 | Q23, Q24 |
| 2. One approval at each wave's start and end | FR-83 to FR-94 | SC-15, SC-18, SC-19 | section 5, changes 1 to 5 and 7; Q25 to Q27 |
| 2a. Interim git push | FR-89 | SC-18 | Q26 |
| 2b. Seed data | FR-88 | SC-15 | none |
| 3. Themes, mocks and sample screens | FR-95 to FR-98 | SC-17 | section 5, change 6; Q22 |

## 9. Plan outline (for G3; tasks after its OK)

In build order, tests first for each:
1. **Intake of a folder:** conversion, checks and drafts (FR-78 to FR-82). The converter library goes in an ADR.
2. **Design inputs:** intake, the design reference, loading and the design check (FR-95 to FR-98).
3. **The wave branch and the switch** (FR-83, FR-84).
4. **The orchestrator's pr gate, rejects and merges into the wave branch,** with the seed-data refresh (FR-87, FR-88, FR-90 to FR-92).
5. **The two approval commands and the packs** (FR-85, FR-86, FR-93, FR-94).
6. **Interim pushes,** after Q26: the credential, its ADR and the Terraform (FR-89).
7. **The end-to-end acceptance** on the sample repository, run by you (SC-15 to SC-19).

**Driver changes:** any change to `tools/sdd.py`, `tools/sdd_governed.py` or `workflows/**` goes to you as a patch, as DR1 and DR2 did.

## Sources used

| Path | Version | Note |
|---|---|---|
| This session's chat | 19 Dec 2026 | the owner's three items, quoted above |
| `tools/sdd-cloud/docs/phase6-intent-to-pr.md` | base `9701229387e` | the five human acts; Q16 to Q21; entry criteria |
| `tools/sdd-cloud/sdd_cloud/intake.py`, `prompts/intake.md` | base `9701229387e` | one UTF-8 intent file; the drafts; the checks |
| `.specify/memory/constitution.md` | base `9701229387e` | Article 2.1; P21 |
| `AGENTS.md`, `governance/prompts/A1-system-baseline.md` | base `9701229387e` | G5; rule 8; human-owned files |
| `governance/decisions/agent-delegation.yaml` (DLG-001) | base `9701229387e` | `not_delegated`; `cloud_job_approvals`; `expires` |
| `governance/agentic/agent-authority-matrix.md` | base `9701229387e` | Git and delivery |
