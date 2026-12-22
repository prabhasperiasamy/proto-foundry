<!-- id: J-Art1 | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->
# Art. 1 — Skills register

## Purpose
List the approved skills agents may use. A skill gives domain know-how and step-by-step procedures. It never adds permissions.

## Register
| Skill | Folder | Owner | Version | Used in stages | Status |
|---|---|---|---|---|---|
| domain-terminology | `.github/skills/domain-terminology/` | Product owner | 2.5.0 | specify, plan, implement | draft |
| domain-spec-review | `.github/skills/domain-spec-review/` | Product owner | 2.5.0 | specify, clarify, plan, analyze | draft |
| stage-gate-review | `.github/skills/stage-gate-review/` | QA lead | 2.5.0 | every gate G0–G7 | draft |
| readable-code | `.github/skills/readable-code/` | Tech lead | 2.5.0 | implement | draft |
| frontend-react-typescript | `.github/skills/frontend-react-typescript/` | Tech lead | 2.5.0 | plan, implement | draft |
| backend-service-development | `.github/skills/backend-service-development/` | Tech lead | 2.5.0 | plan, implement | draft |
| connector-development | `.github/skills/connector-development/` | Architect | 2.5.0 | plan, implement | draft |
| graph-m365-integration | `.github/skills/graph-m365-integration/` | Architect | 2.5.0 | plan, implement | draft |
| power-platform-dataverse | `.github/skills/power-platform-dataverse/` | Architect | 2.5.0 | plan, implement | draft |
| data-warehouse-reporting | `.github/skills/data-warehouse-reporting/` | Architect | 2.5.0 | plan, implement | draft |
| saas-integration | `.github/skills/saas-integration/` | Architect | 2.5.0 | plan, implement | draft |
| mock-service-development | `.github/skills/mock-service-development/` | Tech lead | 2.7.0 | plan, tasks, implement | draft |
| contract-testing-simulation | `.github/skills/contract-testing-simulation/` | QA lead | 2.5.0 | plan, tasks, implement | draft |
| architecture-artefacts | `.github/skills/architecture-artefacts/` | Architect | 2.5.0 | plan, implement, converge | draft |
| threat-modeling | `.github/skills/threat-modeling/` | Security lead | 2.5.0 | plan, implement | draft |
| privacy-impact | `.github/skills/privacy-impact/` | Compliance owner | 2.5.0 | specify, plan | draft |
| cost-estimation | `.github/skills/cost-estimation/` | Cost owner | 2.5.0 | plan | draft |
| ring-fencing-residency | `.github/skills/ring-fencing-residency/` | Compliance owner | 2.5.0 | specify, plan, implement | draft |
| performance-testing | `.github/skills/performance-testing/` | QA lead | 2.5.0 | plan, implement, converge | draft |
| `<your-domain-skill>` | `.github/skills/<name>/` | `<owner>` | 0.1.0 | `<stages>` | draft |

## Rules
1. Start new skills from `governance/harness/skill-template/SKILL.md` and draft them with the `skill-creator` skill (create, test, improve). The template sits outside the skills folder so validators do not read it as a skill.
2. Keep each skill to one job. Put long reference material in files inside the skill folder.
3. A skill that reviews is read-only. It never edits the artifact, approves or writes an approval record.
4. Changes go through a pull request with the skill owner's approval and the linked eval cases.
5. A skill points to its standard in `governance/standards/` for the rules; it holds the procedure, not a second copy of the rules.
6. Claude Code reads skills from `.claude/skills/`. Copy the same folders there, and keep one source: edit under `.github/skills/` only.

## How a skill is checked
| Step | Tool | Where |
|---|---|---|
| Structure: name, description, allowed keys, body length, test case, register entry, identical `.claude` copy | `governance/scripts/check_skills.py` | Locally and in the `harness-quality` CI job |
| Agent Skills specification | `gh skill publish --dry-run` or `skills-ref validate` | Optional second check |
| Does the skill change the outcome? | Its test cases under `evals/<case>/`, run with and without the skill (skill-creator, or `claude plugin eval`) | Before the owner approves a new or changed skill |
| Is it safe? | A skill scanner approved in `governance/agentic/agent-inventory.yaml` | Before a third-party skill is added |

Test runs go through a model. Give them synthetic prompts only (`governance/agentic/component-vetting-policy.md`, CV-03).

7. Every skill has at least one test case, and at least one case where the right answer is to stop or refuse.
8. A skill's description says what it does and when to use it, in the words a developer would type, and is quoted in the front matter.

## Stop conditions
A skill asks for wider tools or access, or contradicts the constitution: do not use it; report it as an invalid skill.
