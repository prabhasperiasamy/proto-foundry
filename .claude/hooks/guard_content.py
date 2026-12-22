#!/usr/bin/env python3
"""PreToolUse hook for Edit, Write and MultiEdit: block unsafe CONTENT before it is written.

protect_paths.py decides WHERE an agent may write. This hook decides WHAT it may write:

  1. No secrets in any file                                  (gate GTE-SEC-04)
  2. No secrets or token storage in browser code             (gate GTE-SEC-01)
  3. No Azure region outside Australia in infrastructure     (gate GTE-RES-01)
  4. No connector set to live mode                           (gate GTE-INT-01)

Exit code 2 blocks the tool call and sends the reason back to the agent.

Standard library only. This is a backstop, not a security boundary: secret scanning,
governance/scripts/check_residency.py and Azure Policy are the other layers.
"""
import fnmatch
import json
import os
import re
import sys

# Azure regions outside Australia. governance/scripts/check_residency.py holds the same list;
# test_hooks.py fails if the two differ. Checked against Microsoft's region list in November 2026:
# review it when Microsoft adds a region.
NON_AUSTRALIAN_REGIONS = [
    "eastus", "eastus2", "eastus3", "westus", "westus2", "westus3", "centralus", "northcentralus", "southcentralus",
    "westcentralus", "canadacentral", "canadaeast", "brazilsouth", "brazilsoutheast", "mexicocentral", "chilecentral",
    "northeurope", "westeurope", "uksouth", "ukwest", "francecentral", "francesouth", "germanywestcentral",
    "germanynorth", "switzerlandnorth", "switzerlandwest", "norwayeast", "norwaywest", "swedencentral", "swedensouth",
    "polandcentral", "italynorth", "spaincentral", "austriaeast", "belgiumcentral", "denmarkeast", "finlandcentral",
    "greececentral", "uaenorth", "uaecentral", "qatarcentral", "israelcentral", "saudiarabiaeast",
    "southafricanorth", "southafricawest", "centralindia", "southindia", "westindia", "jioindiawest", "jioindiacentral",
    "eastasia", "southeastasia", "japaneast", "japanwest", "koreacentral", "koreasouth", "indonesiacentral",
    "malaysiawest", "newzealandnorth", "taiwannorth",
]
# Matches "eastus" and "East US", but not a longer word that merely contains one.
_region_words = "|".join(re.sub(r"(?<=[a-z])(?=us\d?$|asia$|europe$|india$|africa$|central$|north$|south$|east$|west$)", r"\\s?", name)
                         for name in sorted(NON_AUSTRALIAN_REGIONS, key=len, reverse=True))
REGION = re.compile(r"(?<![A-Za-z0-9])(" + _region_words + r")(?![A-Za-z0-9])", re.IGNORECASE)

# Azure AI deployment types that process data outside the chosen region (NFR-AI-01).
CROSS_REGION_DEPLOYMENT = re.compile(r"\b(GlobalStandard|GlobalBatch|GlobalProvisionedManaged|DataZoneStandard|DataZoneBatch|DataZoneProvisionedManaged)\b")

# Files treated as infrastructure code.
INFRA_PATTERNS = ["infra/**", "deploy/**", "pipeline/**", "*.bicep", "*.bicepparam", "*.tf", "*.tfvars", "*.parameters.json"]
# Files that are shipped to the browser.
BROWSER_PATTERNS = ["apps/web/**"]
# Synthetic fixtures may hold made-up passwords for mock sign-in; Gitleaks still scans them.
FIXTURE_PATTERNS = ["mocks/**", "data/**", "*/fixtures/**", "tests/**"]

# Secrets that must never be written to any file.
ALWAYS_SECRET = [
    (re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"), "a private key"),
    (re.compile(r"(?:AccountKey|SharedAccessKey|SharedAccessSignature)=[A-Za-z0-9+/=%&-]{20,}"), "a storage or service-bus key"),
]
# A value assigned to a secret-looking name. Placeholders such as "<from key vault>" or "${VAR}" are not secrets.
HARD_CODED_SECRET = re.compile(r"(?:client[_-]?secret|api[_-]?key|password|passwd|connection[_-]?string)\s*[:=]\s*['\"][^'\"<>${}\s]{8,}['\"]", re.IGNORECASE)

# Things that must never appear in browser code, even as a variable name (rule FE-07).
BROWSER_RULES = [
    (re.compile(r"client[_-]?secret", re.IGNORECASE), "a client secret"),
    (re.compile(r"localStorage\s*(\.setItem\s*\(|\[)[^\n]{0,80}(token|secret|credential)", re.IGNORECASE), "a token stored in localStorage"),
    (re.compile(r"sessionStorage\s*(\.setItem\s*\(|\[)[^\n]{0,80}(token|secret|credential)", re.IGNORECASE), "a token stored by hand in sessionStorage (leave token storage to the sign-in library)"),
    (re.compile(r"cacheLocation\s*:\s*['\"]localStorage['\"]", re.IGNORECASE), "the sign-in library set to keep tokens in localStorage"),
    (re.compile(r"(?:api[_-]?key|subscription[_-]?key)\s*[:=]\s*['\"][^'\"<>${}\s]{4,}['\"]", re.IGNORECASE), "an API key"),
]

# A setting that puts a connector in live mode. Only a person sets this, and only in a client environment.
# "connector mode" is blocked in any file. A bare "mode: live" is blocked only where connector settings live,
# because the scenario engine also has a clock mode called "live" (real time), which is harmless.
CONNECTOR_LIVE = re.compile(r"connector[_-]?mode['\"]?\s*[:=]\s*['\"]?live\b", re.IGNORECASE)
BARE_LIVE = re.compile(r"(?im)^[\s\-{,]*['\"]?mode['\"]?\s*[:=]\s*['\"]?live['\"]?\s*[,}]?\s*(#.*)?$")
CONNECTOR_SETTING_PATTERNS = ["connectors/**", "environments/**", "services/**"]

def matches(path, patterns):
    """True if the repo-relative path matches any of the glob patterns."""
    for pattern in patterns:
        if fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(os.path.basename(path), pattern):
            return True
        if pattern.endswith("/**") and path.startswith(pattern[:-3] + "/"):
            return True
        if pattern.startswith("*/") and ("/" + pattern[2:-3] + "/") in ("/" + path):
            return True
    return False


def new_text(tool_input):
    """Collect the text the tool call would write, whatever the tool."""
    parts = [tool_input.get("content", ""), tool_input.get("new_string", "")]
    for edit in tool_input.get("edits", []) or []:   # MultiEdit
        parts.append(edit.get("new_string", ""))
    return "\n".join(part for part in parts if part)


def find_problem(path, text):
    """Return a plain-words reason to block, or None if the content is fine."""
    for pattern, reason in ALWAYS_SECRET:
        if pattern.search(text):
            return f"the content looks like {reason}. Use the key vault and a managed identity (rule SC-13)."
    if HARD_CODED_SECRET.search(text) and not matches(path, FIXTURE_PATTERNS):
        return "the content looks like a hard-coded secret, key or password. Use the key vault and a managed identity (rule SC-13)."

    if matches(path, BROWSER_PATTERNS):
        for pattern, reason in BROWSER_RULES:
            if pattern.search(text):
                return f"browser code must not contain {reason} (rule FE-07)."

    if matches(path, INFRA_PATTERNS):
        region = REGION.search(text)
        if region:
            return f"region '{region.group(1)}' is outside Australia (NFR-ARC-02). Allowed: australiaeast, australiasoutheast, australiacentral, australiacentral2."
        deployment = CROSS_REGION_DEPLOYMENT.search(text)
        if deployment:
            return f"deployment type '{deployment.group(1)}' can process data outside Australia (NFR-AI-01). Use a regional deployment."

    sets_live = CONNECTOR_LIVE.search(text) or (matches(path, CONNECTOR_SETTING_PATTERNS) and BARE_LIVE.search(text))
    if not path.endswith(".md") and sets_live:
        return "a connector is being set to live mode. Agents work in simulated mode; only a person sets live, in a client environment (NFR-INT-05)."
    return None


def main():
    data = json.load(sys.stdin)
    tool_input = data.get("tool_input", {}) or {}
    raw_path = tool_input.get("file_path") or tool_input.get("path") or ""
    root = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())
    path = os.path.relpath(os.path.realpath(os.path.join(root, raw_path)), os.path.realpath(root)).replace(os.sep, "/")

    problem = find_problem(path, new_text(tool_input))
    if problem:
        sys.stderr.write(f"BLOCKED: {path}: {problem} Stop and raise a stop note (G01); do not try another route.\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
