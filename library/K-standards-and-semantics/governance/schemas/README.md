# Register schemas

One JSON Schema per governance register. A schema fixes the **structure** (which fields exist, which values are allowed, what an ID looks like). People still write the content.

| Register | Schema |
|---|---|
| `governance/gates/gate-catalogue.yaml` | `gate-catalogue.schema.json` |
| `governance/regulatory/obligations-register.yaml` | `obligations-register.schema.json` |
| `governance/semantics/integration-catalogue.yaml` | `integration-catalogue.schema.json` |
| `governance/standards/graph-permission-register.yaml` | `graph-permission-register.schema.json` |
| `governance/standards/technology-radar.yaml` | `technology-radar.schema.json` |
| `governance/standards/licence-consumption-register.yaml` | `licence-consumption-register.schema.json` |
| `governance/agentic/agent-inventory.yaml` | `agent-inventory.schema.json` |

## How they are checked
- `python3 governance/scripts/check_registers.py` validates every register and also checks links between them (for example, every gate an obligation names exists in the gate catalogue).
- The same schemas work with `check-jsonschema --schemafile <schema> <register>` if the team prefers that tool in CI.

## Rules
1. Change a schema in the same pull request as the register change that needs it.
2. A schema never makes a field optional to let a half-filled register pass.

## Stop conditions
A register needs a field or value the schema does not allow: propose the schema change; do not work around it.
