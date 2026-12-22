#!/usr/bin/env python3
"""Check the governance registers: structure first, then the links between them.

  python3 governance/scripts/check_registers.py

1. Structure: each register is validated against its JSON Schema in governance/schemas/.
2. Links:
   - every gate an obligation names exists in the gate catalogue
   - every obligation that applies maps to at least one requirement or gate
   - IDs are unique within each register
   - every tool the harness tooling matrix marks "in_use" is approved in the agent inventory

Needs PyYAML and jsonschema. Run from the repo root. Reads files only; changes nothing.
"""
import json
import os
import sys

import jsonschema
import yaml

SCHEMAS = "governance/schemas"
REGISTERS = {   # register file -> schema file
    "governance/gates/gate-catalogue.yaml": "gate-catalogue.schema.json",
    "governance/regulatory/obligations-register.yaml": "obligations-register.schema.json",
    "governance/semantics/integration-catalogue.yaml": "integration-catalogue.schema.json",
    "governance/standards/graph-permission-register.yaml": "graph-permission-register.schema.json",
    "governance/standards/technology-radar.yaml": "technology-radar.schema.json",
    "governance/standards/licence-consumption-register.yaml": "licence-consumption-register.schema.json",
    "governance/agentic/agent-inventory.yaml": "agent-inventory.schema.json",
}
TOOLING_MATRIX = "governance/agentic/harness-tooling-matrix.yaml"


def load_yaml(path):
    with open(path) as handle:
        return yaml.safe_load(handle)


def structure_problems(path, data, schema_name):
    """Return one message per place the register breaks its schema."""
    with open(os.path.join(SCHEMAS, schema_name)) as handle:
        schema = json.load(handle)
    validator = jsonschema.Draft202012Validator(schema)
    problems = []
    for error in sorted(validator.iter_errors(data), key=lambda e: list(e.path)):
        where = "/".join(str(part) for part in error.path) or "(top level)"
        problems.append(f"{path}: {where}: {error.message[:160]}")
    return problems


def duplicate_ids(path, items, key="id"):
    """Return one message per ID that appears more than once."""
    seen, problems = set(), []
    for item in items:
        value = item.get(key)
        if value in seen:
            problems.append(f"{path}: duplicate {key} '{value}'")
        seen.add(value)
    return problems


def link_problems(data):
    """Check the references between registers. `data` maps register path to its content."""
    gates = data["governance/gates/gate-catalogue.yaml"]["controls"]
    obligations = data["governance/regulatory/obligations-register.yaml"]["obligations"]
    systems = data["governance/semantics/integration-catalogue.yaml"]["systems"]
    gate_ids = {gate["id"] for gate in gates}

    problems = []
    problems += duplicate_ids("gate-catalogue", gates)
    problems += duplicate_ids("obligations-register", obligations)
    problems += duplicate_ids("integration-catalogue", systems)

    for obligation in obligations:
        for gate in obligation.get("gates", []):
            if gate not in gate_ids:
                problems.append(f"{obligation['id']}: names gate '{gate}', which is not in the gate catalogue")
        if obligation["applicability"] == "applies":
            if not obligation.get("requirement_ids") and not obligation.get("gates"):
                problems.append(f"{obligation['id']}: applies, but maps to no requirement and no gate")
        if obligation["applicability"] == "not_applicable" and not obligation.get("reason"):
            problems.append(f"{obligation['id']}: marked not applicable without a reason")
    return problems


def tooling_problems(inventory):
    """A tool the matrix says is in use must be approved in the agent inventory."""
    if not os.path.exists(TOOLING_MATRIX):
        return []
    approved = {tool["name"] for tool in inventory.get("development_tools", []) if tool["status"] == "approved"}
    problems = []
    for row in load_yaml(TOOLING_MATRIX).get("rows", []):
        for stage, entries in (row.get("stages") or {}).items():
            for entry in entries or []:
                if entry.get("status") == "in_use" and entry.get("tool") not in approved and not entry.get("built_in"):
                    problems.append(f"{row['id']} {stage}: '{entry.get('tool')}' is in use but not approved in the agent inventory")
    return problems


def main():
    if not os.path.isdir(SCHEMAS):
        sys.exit(f"REGISTER CHECK ERROR: {SCHEMAS} not found. Run from the repo root.")

    data, problems = {}, []
    for path, schema_name in REGISTERS.items():
        if not os.path.exists(path):
            problems.append(f"{path}: file not found")
            continue
        data[path] = load_yaml(path)
        problems += structure_problems(path, data[path], schema_name)

    if not problems:   # links only make sense once the structure is sound
        problems += link_problems(data)
        problems += tooling_problems(data["governance/agentic/agent-inventory.yaml"])

    for problem in problems:
        print(f"FAIL  {problem}")
    print(f"REGISTER CHECK {'FAILED' if problems else 'PASSED'}: {len(REGISTERS)} register(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
