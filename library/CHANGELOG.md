# Changelog
## 2.8.12 — 10 Dec 2026 — a delegated coordinator keeps a gate watch that cannot lapse
- Agent rules (`A2-AGENTS.md`): an agent that decides gates for a person keeps a recurring check, at least every 30 minutes, of every feature `sdd status` shows as not closed, ready or blocked, read fresh each time; never only a one-shot alarm it must re-arm, and never a hand-kept list of features. A gate unseen for more than 30 minutes is an incident, logged and reported.
- Why: in the first product build (9-10 Dec 2026) the coordinator did not re-arm its one-shot alarm, and its hand-kept feature list lacked two newly started features, so two gates waited about 5 hours unseen.
- No file added or removed.
## 2.8.11 — 1 Dec 2026 — the per-stage model wrapper is a human-owned file
- Protected paths: `tools/agent_stage.py`, the driver's wrapper that sets the model and effort for each stage, is added. An agent must not be able to change which model reviews or builds its own work.
- No file added or removed.
## 2.8.10 — 1 Dec 2026 — first run under Claude Code
- `.claude/settings.json`: the 41 deny rules written as `Write(path)` are removed. Claude Code applies only `Edit(path)` rules to file writes and warned about each one on every run. Each had an `Edit` twin already, so no protection changes; the protected-path hook is unchanged.
- No file added or removed.
## 2.8.9 — 1 Dec 2026 — convergence runs when only expected approvals are stale
- The converge command and the agent rules: a G3 stale for plan documents the tasks told the implementer to update, or a G4 stale because the implementer changed `tasks.md`, is expected at that stage. The agent lists the files and carries on; a person re-approves them at the code gate. On two features running the convergence stage had stopped here and never run.
- The implementer changes `tasks.md` only to tick boxes.
- No file added or removed.
## 2.8.8 — 1 Dec 2026 — traceability check accepts the driver's feature id
- `check_traceability.py`: `--feature` accepts Spec Kit's number, the folder name or a backlog id such as `F-002`, as the gate check already does. One regression check added (56 in all).
- No file added or removed.
## 2.8.7 — 1 Dec 2026 — plan documents updated during implementation
- Agent rules: a G3 reported stale only for plan documents the approved tasks told the implementer to update is expected during implement and converge; a person re-approves them at the code gate.
- The shell guard also blocks an agent from re-approving a gate through the driver's rebind command.
- No file added or removed.
## 2.8.6 — 1 Dec 2026 — implementer's shell rules filled in
- Tool policy: the implementer's allowed commands no longer contain unfilled `<build cmd>` style placeholders. It may run the build, test, lint, type-check and scan commands the approved plan or tasks name, and install the packages the plan names. A package the plan does not name is not installed in an unattended run; it is recorded in the implementation notes.
- No file added or removed.
## 2.8.5 — 30 Nov 2026 — gate check accepts the driver's feature id
The plan stage stopped because the agent ran the gate check with the driver's id (`--feature F-001`), and the check looked for an approval folder of that name instead of `001-...`.
- `check_gate.py`: `--feature` accepts Spec Kit's number, the folder name or a backlog id such as `F-001`, and falls back to the feature Spec Kit says is active. One regression check added (55 in all).
- No file added or removed.
## 2.8.4 — 30 Nov 2026 — tool policy matched to what each stage has to do
The specify stage stopped because its role could not write Spec Kit's active-feature pointer. Fixed, with a pass over every role so the same kind of gap does not surface one run at a time.
- Tool policy: `shell: none` replaced by a named `stage_shell` list (gate and other read-only checks, Spec Kit's own scripts, read-only git). The spec author may write `.specify/feature.json`. The implementer may write `pipeline/**`, `docs/**` and the root build files the approved plan names.
- Agent rules: agent context files and `.github/` are never an agent's to write; skip Spec Kit's context-update step, and propose CI workflows under `pipeline/proposed/` for a person to install.
- No file added or removed.
## 2.8.3 — 30 Nov 2026 — fixes from the third pilot run
- Agent rules: under the driver the worktree is a complete checkout; read and write only inside it. The agent had left it to read the same files from the main checkout and was refused.
- Constitution draft: the three blocking findings of the first real independent review fixed. P3 names its checks, P17 has a source and its checks and sits in order, and Article 9.3 names an owner and where thresholds are recorded.
- No file added or removed.
## 2.8.2 — 30 Nov 2026 — fixes from the second pilot run
The gate checks now pass for the real agent; it stopped on two gaps in the rules instead.
- Tool policy: the constitution steward may write `docs/roadmap.md` (constitution, roadmap and replan stages); the reviewer may write its own report files and nothing else; the implementer may tick tasks and write implementation notes. Before this no role was allowed to write the roadmap, the reviews or the analysis report.
- Agent rules and the manifest template: the manifest and G0 decide what the approved baseline is. A document that calls itself a draft awaiting client approval is still the baseline to build from; client approval matters at release (G7).
- No file added or removed.
## 2.8.1 — 30 Nov 2026 — fixes from the first real pilot run
- `check_gate.py` no longer needs PyYAML: it reads approval records and waivers with a small built-in reader when PyYAML is absent. The pilot agent's python3 had none, so every governed command stopped at its gate check. Two regression checks added (54 in all).
- The shell guard also blocks an agent from resetting a run through the driver.
- No file added or removed.
## 2.8.0 — 30 Nov 2026 — one person in every role, under a waiver
- Charter: one person may hold every role and approve every gate, but only under a recorded single-approver waiver with compensating controls and an expiry date. The release gate (G7) is not covered.
- `check_gate.py`: the rule that a pull request's author cannot approve it is lifted only while `governance/decisions/single-approver-waiver.yaml` names that person and has not expired. Four regression checks added (52 in all).
- Branch-rules checklist: which review rules to leave off while the waiver is in force.
- No file added or removed.
## 2.7.1 — 30 Nov 2026 — works with the speckit-orchestrator driver
- The shell guard blocks an agent from recording a gate decision through the driver (its approve, reject, merge, mark-merged, wave-check and constitution-skip commands). Hook tests: 31.
- The driver's own files are human-owned paths when it is installed: `features.yml`, `agent.env`, `tools/sdd.py`, `tools/sdd_governed.py`, `workflows/**`, `prompts/**`.
- No file added or removed. The bridge itself lives in the orchestrator repository (`tools/sdd_governed.py`, 36 checks in `tests/e2e-governed.sh`).
## 2.7.0 — 30 Nov 2026 — end-to-end test and alignment fixes
Result of a full regression and three independent audits against the overarching requirement. The record is `00-governance/readiness-test-report.md`.
- New: `tools/run_regression.py` (48 checks: library, install, gates end to end, Spec Kit, specifications, tools); `azure-hosting-standard.md` (AZ-01 to AZ-18); skill `mock-service-development` with a test case; template D15 (mock service specification); `protected_paths.py`, one list of human-owned paths shared by the hooks and the CI job.
- Hooks rewritten: the shell guard parses commands and checks write targets; the content guard covers region display names, cross-region AI deployments, browser-side secrets and a connector set to live. Hook tests grew from 19 to 30.
- Checks: residency and Graph-scope checks rewritten; the gate check validates changed approval records and reports approvals made stale; traceability accepts every ID style in the specifications.
- CI: actions and images pinned by hash; inputs passed through the environment; both workflows pass actionlint and zizmor. They have still not run on GitHub.
- Gate catalogue: connector controls GTE-INT-01 to 06, and an `enforcement_status` on every control (5 working, 9 partly, 8 review only, 5 not built).
- Guidance: path-rule globs match the real layout; role agents, overlays, templates and reviews cover connectors, mocks, the three modes and direct calls; 11 eval cases added (65 in all).
- Templates D01, D04, D06, D07, D10 and D11 updated for the five baseline inputs, privacy threats, the eight data classes, the two test suites and connector identity.
- Follows draft specifications FS v1.5, NFR v1.5, SIM v1.5 and SYN v1.3.
- Fixed in passing: a duplicate key in `technology-radar.yaml`; two hook-test strings that the secret scanner flagged.
## 2.6.0 — 30 Nov 2026 — aligned to the 26-connector scope
Follows the draft Integration Simulation Specification v1.3: a real connector and a mock service for every backend, Microsoft 365 included.
- Rebuilt `integration-catalogue.yaml`: one entry per connector (CON-01 to CON-26), with wave, whose permissions it uses, its mock, its sandbox and when it may go live. Six systems added (Outlook calendar, Excel, consultation portal, Power Apps, database, reporting tool). Existing system IDs are unchanged. Its schema now requires the new fields.
- Connector standard: mock services for every backend (CF-17 to CF-22); simulated mode needs no tenant; the UST tenant is the sandbox. Microsoft guardrails MS-20 and MS-30, IA-05 and SAAS-01 reworded to match.
- Technology radar: Dynamics 365, Power Pages, Power Apps, Microsoft 365 Copilot and local agents, data warehouse, database, reporting tools and SaaS moved from hold to trial, meaning "connector built and tested against a mock". Live use is still governed by the catalogue and NFR-INT-02.
- Connector skill, its test case and two path rules updated: a `not_approved` entry may be built against its mock but never switched to live.
- The specifications this follows are drafts awaiting approval; the review record says so.
## 2.5.0 — 30 Nov 2026 — harness built and checked with open-source tools
Result of reviewing the library against the *Harness Tooling Matrix* (31 harness files, 55 tools). The adapted matrix, with the status of every tool, is `K-standards-and-semantics/governance/agentic/harness-tooling-matrix.yaml`.
- Skills rebuilt with the skill-creator: descriptions now say what the skill does and when to use it, each skill explains why it matters, and all 18 have test cases under `evals/` (19 cases) in the layout `claude plugin eval` reads. The validator found three skills with invalid front matter (two descriptions with an unquoted colon, and the template); all fixed. The template moved to `governance/harness/skill-template/` so validators do not read it as a skill.
- Pilot evaluation of `readable-code`, two cases, one run each: 9 of 9 assertions with the skill, 6 of 9 without, for about 13,000 more tokens per task. Three assertions pass either way, so they do not show what the skill adds.
- Added checks that ship with the library: `check_skills.py`, `check_registers.py` (seven JSON Schemas plus links between registers) and `test_hooks.py` (19 tests). The register check found unquoted `no` values read as `false` in the licence register; fixed.
- Added Copilot hooks (`.github/hooks/governance.json` and an adapter that runs the same three guardrail scripts as Claude Code). Written from GitHub's reference and unit-tested with crafted payloads; **not yet run inside Copilot**.
- Added policy as code for Gitleaks, Spectral, dependency-cruiser and Conftest, and a `harness-quality` CI workflow that also runs actionlint, zizmor and yamllint. All seven tools were then installed under `.tools/` in the repo (not committed) and run: the Conftest policy passes its 6 tests; Gitleaks, Spectral and dependency-cruiser each catch planted violations and pass clean inputs; the registers pass yamllint and check-jsonschema.
- Fixed, found by zizmor: five script-injection risks in `sdd-gates.yml` (pull-request values pasted into shell commands; now passed as environment variables), a checkout that kept credentials, and twelve unpinned actions and container images (now pinned to commits and digests). The protected-files check in that workflow now also covers `.github/hooks`, `.github/skills`, `.github/instructions`, CODEOWNERS, `AGENTS.md` and `CLAUDE.md`.
- Found: dependency-cruiser 18.9.0 reads no files under TypeScript 7 and still passes. The CI step now fails when zero modules were checked.
- Still not run: the `harness-quality` workflow on GitHub; the policy configs on real contracts and code (none exist yet); the Copilot hook inside Copilot.
- Added the component vetting policy and a development-tools section in the agent inventory. Every tool is `proposed` until the security lead approves it; a tool marked in use without approval fails `check_registers.py`.
- Not adopted, with reasons in the matrix: AgentRC, APM, Ruler, LinkML, Structurizr, custom MCP servers, and everything for metering identifiers, the Common Information Model and spatial data.
## 2.4.0 — 30 Nov 2026 — product standards, skills and guardrails
Result of stress-testing the library against the Governance Pack v2 (DNSP). Full record: `00-governance/pack-alignment-review.md`.
- Added: folder `K-standards-and-semantics/` — charter, gate catalogue (21 controls), obligations register and domain overlay; fourteen standards (technology radar, code readability, frontend, backend, integration, connectors, Microsoft 365 and Power Platform with a Graph permission register, API contracts, data stores and reporting, SaaS, security, data classes and privacy, quality, cost with a licence register); integration catalogue, system-of-record matrix and mapping rules; AI-assisted development policy, agent authority matrix, agent inventory and agentic threat model.
- Added: ten path rules (frontend, services, connectors, Graph, data and reporting, SaaS, readability, ring-fencing, simulation, review-only); fifteen skills; five artifact templates (D10–D14); three review prompts (E12–E14); fourteen eval cases.
- Enforced: `guard_content.py` blocks secrets, browser-side secrets and non-Australian regions at write time; `check_residency.py` and `check_graph_scopes.py` run in CI; the new governance paths and `.github/instructions/` are human-owned in the permission rules, both hooks, CODEOWNERS and the CI job; deploy commands for Azure and Power Platform are blocked; the gate script now treats `apps/`, `services/`, `connectors/` and the other product folders as needing G4.
- Changed: constitution draft Part A now holds seventeen product principles, each with a source and a gate control; `AGENTS.md` gained the product, a domain primer, pair-development rules and a "never" list; preset spec, plan, tasks and checklist additions rewritten for the product; code review (E06), implementer (B08), architect (B04), pull request template and four existing path rules updated.
- Found, not fixed (people decide): eleven conflicts between the baseline specifications and the target architecture, and eight remaining gaps. See the review record.
- Tested: hooks, CI checks, install rehearsal, inventory check, and preset and extension install on `specify-cli` 0.12.11. Not tested: eval cases against an agent; a `/speckit.*` run end to end; Copilot.
## 2.3.0 — 29 Nov 2026 — readiness fixes
Found by rehearsing a full install and running the gate, traceability and hook checks end to end.
- Fixed: ticking a task in `tasks.md` made the G4 approval stale, which would have blocked implementation after the first task. The gate hash now ignores tick state in `tasks.md` only.
- Fixed: the constitution and the baseline manifest are human-owned and agent edits to them are blocked, but B00, B01 and the constitution overlay told the agent to write them. Agents now draft to `governance/packs/…` and a person copies the draft into place.
- Fixed: traceability checker missed IDs with a letter in the number (`NFR-SEC-A09`) and baseline-specific prefixes. Extra prefixes go in `governance/trace-prefixes.txt`.
- Added: `tools/install_into_repo.py`, which copies the library into a product repo and creates the starter folders and files the prompts expect.
- Documented: PyYAML is required by `check_gate.py`; baseline documents belong in `governance/baseline/`, not `specs/`.
## 2.2.0 — 29 Nov 2026 — agentic harness added
- Added: folder `J-agentic-harness/` — a constitution draft with one article per harness component, a detail file for each, four YAML files (glossary, context manifest, tool policy, memory policy) and four skills. Built from `agentic-harness-pack` (base) and `spec-kit-harness` (two skills, interpretation decisions, checkpoint fields, rollout checklist).
- Removed overlap: one `AGENTS.md` (A2, now lists the harness files); one eval file (six harness cases added, linked to asset `J`); `tool-policy.yaml` is the source for tool access and A5 points to it; gate tables are not repeated outside `gate-model.md`.
- Enforced: `governance/harness/**`, `governance/mcp-allowlist.yaml` and the skills folders are now human-owned in the Claude Code rules, both hooks, CODEOWNERS and the CI job.
- Not taken from `spec-kit-harness`: its `gates.json` and second `check_gate.py` (a different gate model).
## 2.1.0 — 29 Nov 2026 — inventory frozen
Hybrid of this library and `github-spec-kit-prompt-library`. See `00-governance/FROZEN-INVENTORY.md`.
- Fixed: preset, extension and workflow required Spec Kit `>=1.4.0` and would not install on the released CLI (0.12.11). Now `>=0.12.0`.
- Fixed: long overlay descriptions broke the front matter of generated commands. Now one line each.
- Fixed: traceability checker only knew `FR-###` / `NFR-###`. It now also accepts area-qualified IDs such as `FS-CAP-01` and `NFR-SEC-12`.
- Fixed: reviewer prompts told a read-only reviewer to save a file. They now return findings for a person to save.
- Fixed: compiled `__pycache__` files removed from the library, inventory and manifest.
- Added from the portable library: delegation control (G09), resume after stop (G10), baseline and constitution review (E00), change impact review (E11), defect triage role (B11), user acceptance record (D09), audit and evidence summary (F16), prompt evaluator (I01).
- Added: path rules for Power Platform solutions and for in-product AI prompts; Observed / Inferred evidence labels, run budget and redaction rules; gate checks before specify, plan and converge; reviews-per-gate table.
- Added: `tools/build_inventory.py` (rebuild and drift check); registry marked `inventory_status: frozen`.
## 2.0.0 — 29 Nov 2026
Rebuilt as a governed library with guide, enforce and evidence layers. Aligned to Spec Kit 1.4.x stages (constitution, specify, clarify, plan, checklist, tasks, analyze, implement, converge).
- Added: installable Spec Kit preset that wraps core commands (no forking), extension with gate hooks, workflow with human gates.
- Added: approvals bound to file hashes, stale-approval detection, traceability checker, CI gate job.
- Added: Claude Code permissions and blocking hooks; Copilot instructions and agent tool limits; CODEOWNERS; ruleset checklist.
- Added: intake/baseline stage (G0), convergence stage (G6), release (G7); independent reviewer prompts; exception prompts; prompt registry, change control and eval cases.
