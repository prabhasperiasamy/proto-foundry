#!/usr/bin/env python3
"""Check that every Microsoft permission used in the code is approved (gate GTE-SEC-02).

  python3 governance/scripts/check_graph_scopes.py

Fails when:
  1. A file names a permission scope that is not `status: approved` in
     governance/standards/graph-permission-register.yaml.
  2. A file names a scope the register bans outright.
  3. An app manifest asks for an application permission ("type": "Role") and the register
     has no approved application entry. This is how an application-wide mailbox
     permission would appear, since manifests list permissions by identifier, not by name.
  4. The register itself lists, as an application permission, a scope that is banned for
     application use (NFR-SEC-A07).

A scope is only looked for inside quotes, so ordinary code such as Team.Create() is not flagged.

Needs PyYAML. Run from the repo root. Reads files only; changes nothing.

Limits: consent granted by hand in a tenant cannot be seen here; the access review covers that.
"""
import os
import re
import sys

import yaml

REGISTER = "governance/standards/graph-permission-register.yaml"

SOURCE_FOLDERS = ["apps", "services", "connectors", "packages", "solutions", "infra", "tenant", "pipeline", "environments", "mocks"]
SOURCE_SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".json", ".cs", ".py", ".bicep", ".yml", ".yaml", ".xml", ".ps1", ".sh")
SKIP_FOLDERS = {".git", "node_modules", "dist", "build", "generated"}

QUOTED = re.compile(r"""["']([^"'\s]{3,120})["']""")
# Resource.Action or Resource.Action.Constraint, for example Mail.Read, Sites.Selected, Directory.AccessAsUser.All.
ACTIONS = "Read|ReadWrite|ReadBasic|Send|Selected|FullControl|Manage|Create|Write|AccessAsUser|Use|Join|Invoke|Export|Import"
NAMED_SCOPE = re.compile(rf"^(?:https://graph\.microsoft\.com/|api://[^/]+/)?([A-Z][A-Za-z]+\.(?:{ACTIONS})(?:\.[A-Z][A-Za-z]+)?)$")
# Scopes with their own shape: a resource's default scope, and delegated access to Dataverse or SharePoint.
OTHER_SCOPE = re.compile(r"^(?:https?://[^\s/]+/|api://[^/]+/)(\.default|user_impersonation|access_as_user|AllSites\.[A-Za-z]+)$")
APPLICATION_ROLE = re.compile(r"""["']type["']\s*:\s*["']Role["']""")


def load_register():
    """Return (approved scopes, has an approved application entry, banned scopes, problems in the register)."""
    with open(REGISTER) as handle:
        register = yaml.safe_load(handle)
    rules = register.get("rules", {})
    banned = set(rules.get("banned_scopes", []))
    banned_for_applications = set(rules.get("banned_application_scopes", []))

    approved, application_approved, problems = set(), False, []
    for entry in register.get("permissions", []):
        scope = entry.get("scope", "")
        if entry.get("type") == "application" and scope in banned_for_applications:
            problems.append(f"{REGISTER}: '{scope}' is listed as an application permission, which is banned")
        if entry.get("status") == "approved":
            approved.add(scope)
            approved.add(scope.rsplit("/", 1)[-1])            # "api://x/access_as_user" also approves "access_as_user"
            application_approved = application_approved or entry.get("type") == "application"
    return approved, application_approved, banned, problems


def source_files():
    for folder in SOURCE_FOLDERS:
        for directory, subfolders, names in os.walk(folder):
            subfolders[:] = [name for name in subfolders if name not in SKIP_FOLDERS]
            for name in names:
                if name.endswith(SOURCE_SUFFIXES):
                    yield os.path.join(directory, name)


def scan():
    """Return ({scope: first place found}, [places where an application role is requested])."""
    scopes, roles = {}, []
    for path in source_files():
        with open(path, errors="ignore") as handle:
            for line_number, line in enumerate(handle, 1):
                place = f"{path}:{line_number}"
                if APPLICATION_ROLE.search(line):
                    roles.append(place)
                for text in QUOTED.findall(line):
                    match = NAMED_SCOPE.match(text) or OTHER_SCOPE.match(text)
                    if match:
                        scopes.setdefault(match.group(1), place)
    return scopes, roles


def main():
    if not os.path.exists(REGISTER):
        sys.exit(f"GRAPH SCOPE CHECK ERROR: {REGISTER} not found. Run from the repo root.")

    approved, application_approved, banned, problems = load_register()
    scopes, roles = scan()
    for scope, place in sorted(scopes.items()):
        if scope in banned:
            problems.append(f"{place}: '{scope}' is banned by the permission register")
        elif scope not in approved:
            problems.append(f"{place}: '{scope}' is not approved in the permission register")
    if roles and not application_approved:
        problems.append(f"{roles[0]}: an application permission is requested, but the register has no approved application entry "
                        f"({len(roles)} place(s))")

    for problem in problems:
        print(f"FAIL  {problem}")
    print(f"GRAPH SCOPE CHECK {'FAILED' if problems else 'PASSED'}: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
