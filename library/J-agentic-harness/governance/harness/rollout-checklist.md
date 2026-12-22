<!-- id: J-rollout | version: 2.4.0 | owner: tech-lead | stage: before first use | status: draft -->
# Harness rollout checklist

## Purpose
The steps people complete before agents are allowed to write in the product repo.

- [ ] Settle the conflicts in `governance/pack-alignment-review.md` (target architecture versus the baseline) and update the baseline specifications.
- [ ] Compliance owner signs `governance/regulatory/domain-overlay-applicability.md` and confirms each entry in `obligations-register.yaml`.
- [ ] Security lead and compliance owner approve each entry in `governance/agentic/agent-inventory.yaml`, including where each agent and model processes data.
- [ ] Owners confirm every **Proposed** value in `governance/standards/` and pin versions in `technology-radar.yaml`.
- [ ] Security lead approves the entries in `graph-permission-register.yaml` that the first feature needs.
- [ ] Tech lead installs the readability lint config and adds lint, type check, format and the residency and scope checks as required CI jobs.
- [ ] Security lead vets each tool in `governance/agentic/harness-tooling-matrix.yaml` that the team will use and approves it in `agent-inventory.yaml`.
- [ ] Run `check_skills.py`, `check_registers.py` and `test_hooks.py`; run the `harness-quality` workflow on a throwaway branch and fix what its third-party tools reject.
- [ ] Copilot users: run Copilot CLI locally, ask it to edit `AGENTS.md`, and confirm `.github/hooks/governance.json` denies it.
- [ ] Pin the Spec Kit version, the coding agent and the model. Record them in the decision log.
- [ ] Fill every `<...>` placeholder in the constitution draft, the harness files and the YAML files.
- [ ] Install PyYAML for the Python that runs `governance/scripts/check_gate.py` (`python3 -m pip install pyyaml`).
- [ ] Put the baseline documents in `governance/baseline/`. Keep `specs/` for Spec Kit feature folders only.
- [ ] List any extra requirement-ID prefixes in `governance/trace-prefixes.txt`.
- [ ] A person copies the filled constitution draft to `.specify/memory/constitution.md`, runs `/speckit.constitution`, accepts the agent's draft and approves G1.
- [ ] Name a real person (and a stand-in) for every approver role in `governance/gate-model.md` and CODEOWNERS.
- [ ] Fill `glossary.yaml` from the approved baseline; each term owner approves their terms.
- [ ] Set retention in `memory-policy.yaml` and limits in `tool-policy.yaml`.
- [ ] Make `.claude/settings.json`, the agent `tools:` lists and A5 match `tool-policy.yaml`.
- [ ] Turn on the branch rules (`rulesets-checklist.md`) and the `sdd-gates` CI job.
- [ ] Confirm agents hold no production credentials and reviewers are read-only.
- [ ] Run every eval case on a throwaway repo, including the red-team cases.
- [ ] Pilot one low-risk feature from specify to converge. Review the evidence at each gate before wider use.
