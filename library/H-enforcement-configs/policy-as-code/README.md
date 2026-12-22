# Policy as code

Configuration for open-source checkers, so that a rule in a standard is enforced by a maintained tool rather than by a prompt or a script written here. Copy the contents of this folder to the repo root (`tools/install_into_repo.py` does this).

| File | Tool | Enforces | Standard rule | Run locally on 30 Nov 2026 |
|---|---|---|---|---|
| `.gitleaks.toml` | Gitleaks | No secrets anywhere; no real government or client mail domain in test data | SC-13, SYN-SAF-06 | Gitleaks 8.30.1: both a planted token and a real-domain address in a fixture were found; a simulation-domain fixture and a governance document were not; a freshly installed repo scans clean |
| `.spectral.yaml` | Spectral | Every contract field has a data class; errors use problem details; operations declare security | API-05, API-06, API-09 | Spectral 6.17.1: a good sample contract passes; a bad copy fails each of the four custom rules |
| `.dependency-cruiser.cjs` | dependency-cruiser | The browser app does not import services or connectors; domain code imports no vendor SDK; vendor SDKs stay inside connectors | FE-02, BE-04, IA-02 | dependency-cruiser 18.9.0 with TypeScript 6.0.3: an allowed sample structure passes; five planted imports each break the intended rule |
| `policy/residency.rego`, `policy/residency_test.rego` | OPA / Conftest | Infrastructure resources are in Australian regions only | NFR-ARC-02, GTE-RES-01 | Conftest 0.71.1: 6 of 6 policy tests pass; a sample template in 'East US' is denied and an Australian one passes |

The configs were run against small sample inputs, not real product code, because there is none yet. Re-run them when the first contract and the first code exist. The CI job is `.github/workflows/harness-quality.yml`; it passes actionlint 1.7.12 and zizmor 1.33.1 but has not yet run on GitHub.

## Known limit
dependency-cruiser 18.9.0 does not support TypeScript 7. With it, the tool reads no files and still reports success. The CI step fails when zero modules were checked. Pin a TypeScript version the tool supports, or upgrade the tool, when the technology radar is confirmed at G3.

## Why these as well as the Python checks
`check_residency.py` and `guard_content.py` catch a literal region in source text. Conftest checks the compiled template, which also catches a region built from a default parameter. The two overlap on purpose: the hook stops an agent at write time, and `check_residency.py` stops a pull request. The CI job runs this policy's unit tests; add a step that compiles the templates and runs `conftest test` on them once infrastructure code exists.

## Rules
1. Each rule names the standard rule it enforces, so a failure can be traced back.
2. The allowed regions here must match `governance/standards/technology-radar.yaml`.
3. Globs follow the proposed repository layout (`governance/standards/README.md`). Confirm them at G3.
4. A rule is never loosened to get a pass. Change the standard first, by change request.

## Stop conditions
A tool rejects a config in this folder: fix the config and record the fix; do not disable the job.
