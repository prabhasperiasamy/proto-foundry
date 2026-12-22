# Governance scripts
Copy to `governance/scripts/`. Need Python 3.9+ and `pip install pyyaml` (all except check_traceability).

| Script | What it does |
|---|---|
| `check_gate.py` | Approval exists, is human, is not the PR author, and every approved file still matches its recorded SHA-256. `--ci` works out the gate each changed feature needs. |
| `check_traceability.py` | Every functional and non-functional ID in `spec.md` has tasks; from implement on, has tests; every task has trace IDs. Accepts plain IDs (`FR-012`) and area-qualified IDs (`FS-CAP-01`, `NFR-SEC-12`). |
| `check_residency.py` | Every literal `location` in infrastructure code is an allowed Australian region (from `governance/standards/technology-radar.yaml`). Reports baseline systems in the integration catalogue with no recorded processing location; `--strict` fails on them. Cannot see a region passed in at deploy time: Azure Policy covers that. |
| `check_graph_scopes.py` | Every Microsoft Graph scope named in code, manifests or infrastructure is `approved` in `governance/standards/graph-permission-register.yaml`; banned scopes and banned application permissions fail. |
| `check_skills.py` | Every skill meets the Agent Skills specification, is under 500 lines, has a test case, is in the skills register, and its `.claude/skills` copy is identical. |
| `check_registers.py` | Every register matches its JSON Schema in `governance/schemas/`; gates named by obligations exist; a tool marked in use is approved in the agent inventory. Needs `jsonschema`. |
| `test_hooks.py` | 19 unit tests that send the hooks crafted tool calls and check each is allowed or blocked, for Claude Code and for the Copilot adapter. |

For `tasks.md`, ticking a task box does not make the G4 approval stale; any other change does. Use `check_gate.py --hash` (not `shasum`) to get the hash for an approval record.

Tested on a sample repo: pass, missing gate, stale approval, bot approver, author-as-approver and CI branch cases. The residency and scope checks were tested for clean, failing and strict cases (v2.4.0).
