# J — Agentic harness

The nine components of the agentic harness, as one short constitution plus separate detail files. This folder is laid out exactly as the files sit in your product repo: copy its contents to the repo root.

## The rule: a short constitution, separate detail files

| Put in `constitution.md` | Put in separate files |
|---|---|
| The **rules that never change** for each component (one short article each) | The **how**: lists, settings, procedures, glossaries, limits |
| Changed rarely; approved by tech lead and architect at gate G1 | Changed more often; each with its own owner |
| Read by nearly every `/speckit.*` command | Loaded only by the stage or agent that needs it |

Why:
1. **Spec Kit checks every plan against the constitution**, and `/speckit.analyze` treats a breach of any "must" as Critical. That needs a short list of testable rules, not a manual.
2. **Context cost.** Every stage loads the constitution. Glossaries and tool lists would crowd out the spec.
3. **Different owners and pace.** The glossary and tool limits change often; principles should not.
4. **Some items need a machine-readable format:** YAML for tools, context, memory and the glossary; `SKILL.md` folders for skills.

Rule of thumb: a "must / must never" for the whole product goes in the constitution. A list, value, step or example goes in its own file, and the constitution links to it.

## Where each component lives

| Component | Constitution article | Detail file(s) |
|---|---|---|
| Skills | Art. 1 | `.github/skills/<name>/SKILL.md`, `governance/harness/skills-register.md` |
| Guardrails | Art. 2 | `governance/harness/guardrails.md` |
| Semantic governance | Art. 3 | `governance/harness/semantic-governance.md`, `glossary.yaml` |
| Context engineering | Art. 4 | `governance/harness/context-engineering.md`, `context-manifest.yaml` |
| Tool governance | Art. 5 | `governance/harness/tool-governance.md`, `tool-policy.yaml` |
| Agent orchestration | Art. 6 | `governance/harness/agent-orchestration.md` |
| Memory management | Art. 7 | `governance/harness/memory-management.md`, `memory-policy.yaml` |
| Human-in-the-loop | Art. 8 | `governance/harness/human-in-the-loop.md` |
| Observability and evaluation | Art. 9 | `governance/harness/observability-evaluation.md` |

## What this folder does not hold, on purpose

Each of these exists once, elsewhere in the library, so there is nothing to keep in step:

| Item | Single home |
|---|---|
| `AGENTS.md` | `A-foundation-instructions/A2-AGENTS.md` (it lists the harness files to read) |
| Eval cases | `I-prompt-evaluation/eval-cases.yaml` (harness cases are linked to asset `J`) |
| Gates, approvers, reviews | `00-governance/gate-model.md` and folder F |
| MCP server list | `H-enforcement-configs/mcp-allowlist.yaml` |
| Permission rules, hooks, CI | Folder H |

## Skills in this folder
Three process skills (`domain-terminology`, `domain-spec-review`, `stage-gate-review`) and fifteen technical and assurance skills added in v2.4.0: readable code, frontend, backend services, connectors, Microsoft Graph, Power Platform and Dataverse, data stores and reporting, SaaS, contract testing and simulation, architecture artefacts, threat modelling, privacy, cost, ring-fencing and residency, performance testing. Each skill holds the procedure and points to its standard in `governance/standards/` (folder K) for the rules.

## How to use
1. Copy this folder's contents to the repo root. For Claude Code, also copy `.github/skills/*` to `.claude/skills/`.
2. Replace every `<...>` placeholder.
3. A person fills the constitution draft and copies it to `.specify/memory/constitution.md` (agents cannot write that file). Then run `/speckit.constitution` so the agent checks it against the baseline and proposes changes in `governance/packs/constitution/constitution.draft.md`. People accept the draft, copy it into place and approve G1.
4. Fill the YAML files. Their owners approve them by pull request.
5. Work through `governance/harness/rollout-checklist.md` before agents write anything.
