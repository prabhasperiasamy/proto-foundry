#!/usr/bin/env bash
# Self-test of the sdd-cloud job image (tasks T004; spec FR-01 to FR-05, R15, R17, Q13, Q14).
# The Dockerfile runs it as its last build step, and anyone can run it in a built image:
#   docker run --rm sdd-cloud:local /opt/sdd-cloud/image/self-test.sh
# It prints every pinned version and stops at the first check that does not hold. The expected
# versions come from the SDD_PIN_* variables the Dockerfile sets from its own pins.
set -euo pipefail

fail() {
  echo "SELF-TEST FAILED: $*" >&2
  exit 1
}

# expect_version <name> <printed version> <pinned version>
expect_version() {
  printf '%-12s %s\n' "$1" "$2"
  [[ "$2" == *"$3"* ]] || fail "$1 is '$2', pinned $3"
}

echo "== Pinned versions"
expect_version node "$(node --version)" "v${SDD_PIN_NODE}"
expect_version npm "$(npm --version)" "${SDD_PIN_NPM}"
expect_version uv "$(uv --version)" "${SDD_PIN_UV}"
expect_version specify "$(uv tool list | grep '^specify-cli')" "v${SDD_PIN_SPEC_KIT}"
expect_version claude "$(claude --version)" "${SDD_PIN_CLAUDE_CODE}"
expect_version gitleaks "$(gitleaks version)" "${SDD_PIN_GITLEAKS}"
expect_version playwright "$(jq -r '.packages["node_modules/@playwright/test"].version' /opt/npm-warm/package-lock.json)" "${SDD_PIN_PLAYWRIGHT}"
python_version="$(python3 -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])')"
printf '%-12s %s\n' python3 "$python_version"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || fail "tools/sdd.py needs Python 3.10 or later"

echo "== The agent's python3 has what the governance scripts and hooks import (spec FR-05, SC-01)"
# The agent runs governance/scripts/check_*.py and the hooks with this python3, as the laptop does
# with its own; the laptop's has PyYAML (phase1-evidence.md, defect 3). jsonschema is allowed: only
# check_registers.py imports it, and the laptop's python3 lacks it too. Remove the allowance when
# the laptop has it.
python3 /opt/sdd-cloud/image/check_agent_python.py --allow jsonschema \
  /opt/sdd-cloud/sdd-package/governance/scripts /opt/sdd-cloud/sdd-package/.claude/hooks \
  || fail "the agent's python3 cannot import a module the governance scripts or hooks need"
echo "pyyaml       $(python3 -c 'import yaml; print(yaml.__version__)') (the agent's python3)"

echo "== The job's own Python environment (ADR-SDDC-05)"
/opt/sdd-cloud/venv/bin/python -c 'import yaml, google.cloud.storage, google.cloud.run_v2; print("job venv     pyyaml", yaml.__version__, "| storage", google.cloud.storage.__version__)' \
  || fail "the job's Python environment lacks its pinned libraries"
[[ ":$PATH:" != *":/opt/sdd-cloud/venv/bin:"* ]] || fail "the job's Python environment is on the agent's PATH"

echo "== Browser: Playwright's Chromium, never Google Chrome (spec Q14, D16)"
chromium="$(find "$PLAYWRIGHT_BROWSERS_PATH" -path '*chromium-*' -name chrome -type f | head -n 1)"
[[ -n "$chromium" ]] || fail "Playwright's Chromium is not in $PLAYWRIGHT_BROWSERS_PATH"
echo "chromium     $("$chromium" --version)"
if command -v google-chrome >/dev/null || command -v google-chrome-stable >/dev/null || [[ -e /opt/google/chrome ]]; then
  fail "Google Chrome is installed; the job must use Playwright's Chromium"
fi
# The job removes the variable sdd-cloud.yaml names in browser_channel_env before the tests run (job/entrypoint.py), so the tests fall back to Playwright's Chromium.

echo "== Font: Roboto is the default sans-serif (spec R15, Q13)"
font="$(fc-match sans-serif)"
echo "sans-serif   $font"
[[ "$font" == *Roboto* ]] || fail "the default sans-serif font is not Roboto"

echo "== User and credentials"
echo "user         $(id)"
[[ "$(id -u)" != "0" ]] || fail "the image runs as root"
for name in ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN CLAUDE_CODE_USE_VERTEX CLAUDE_CODE_USE_BEDROCK; do
  [[ -z "${!name+set}" ]] || fail "$name is set in the image; credentials arrive only at run time"
done
echo "credentials  none in the image"
[[ "${DISABLE_UPDATES:-}" == "1" ]] || fail "DISABLE_UPDATES is not 1: Claude Code could update itself"
[[ -n "${CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC:-}" ]] || fail "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC is not set"
echo "updates      off (DISABLE_UPDATES, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC)"

echo "== Guardrail hooks of the pinned SDD package"
# One test may fail, by the owner's decision of 8 Dec 2026: DLG-001 relaxes guard_bash.py while the
# human-owned test still expects the strict rule (implementation-notes.md, T004). Every other hook
# test must pass. Remove the allowance when the hook rule is restored.
allowed_hook_failure="GuardBashTests.test_an_agent_cannot_record_a_gate_decision"
python3 /opt/sdd-cloud/image/run_hook_tests.py /opt/sdd-cloud/sdd-package "$allowed_hook_failure" \
  || fail "governance/scripts/test_hooks.py"

echo "== The repository's Claude Code settings apply in a job (spec FR-05)"
# With the real pinned Claude Code, in a throwaway home and repository (nothing is left in the
# image): untrusted, it must print the warning the job's check looks for; trusted, it must not.
# No credential is set, so Claude Code stops at sign-in and nothing is sent anywhere.
/opt/sdd-cloud/venv/bin/python - <<'PY' || fail "the job's Claude Code settings check (sdd_cloud/claude_settings.py)"
import json, os, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/opt/sdd-cloud")
from sdd_cloud.claude_settings import RepositorySettingsIgnored, check_repository_settings_apply, trust_repository
with tempfile.TemporaryDirectory() as folder:
    home, repo = Path(folder, "home"), Path(folder, "repo")
    home.mkdir()
    (repo / ".claude").mkdir(parents=True)
    (repo / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"allow": ["Bash(ls:*)"]}}))
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    env = {**os.environ, "HOME": str(home)}
    try:
        check_repository_settings_apply(repo, env)
        sys.exit("an untrusted repository raised no warning: the check no longer matches this Claude Code")
    except RepositorySettingsIgnored:
        pass
    trust_repository(home, repo)
    check_repository_settings_apply(repo, env)
print("settings     the repository's allow list applies once the job trusts the repository")
PY

echo "== Secret scan of the image"
# Every top-level folder except the kernel's virtual ones, which are not files in the image. The
# config keeps gitleaks' default rules and allows only the vendor files the owner approved
# (gitleaks-image.toml). A finding prints its rule and file, never the value.
report=/tmp/self-test-gitleaks.json
for folder in /*; do
  case "$folder" in /proc | /sys | /dev) continue ;; esac
  if ! gitleaks dir "$folder" --config /opt/sdd-cloud/image/gitleaks-image.toml --no-banner --redact \
       --log-level error --report-format json --report-path "$report"; then
    jq -r '.[] | "finding      \(.RuleID) in \(.File):\(.StartLine)"' "$report"
    fail "gitleaks found something in $folder"
  fi
  rm -f "$report"
done
echo "gitleaks     nothing found"

echo "SELF-TEST PASSED"
