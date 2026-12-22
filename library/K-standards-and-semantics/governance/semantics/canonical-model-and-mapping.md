<!-- id: K-canonical-model | version: 2.4.0 | owner: architect | stage: plan,implement | status: draft -->
# Canonical data model and field mapping rules

## Purpose
Say how the shared data model is written, and how a field is mapped between that model and each target system, so every connector maps the same way and every field keeps its meaning and its data class.

Rules are **Proposed**; the architect confirms them at G3.

## The canonical model

- One model for the whole product, kept in `packages/canonical-model/` as JSON Schema files, one file per entity.
- Entities and names come from the Functional Specification section 5.2 and use the glossary `code_name`.
- TypeScript types are generated from the schemas. Nobody writes them by hand.

### What every field carries

```json
{
  "sentiment": {
    "type": "string",
    "enum": ["positive", "neutral", "negative"],
    "description": "Assessed sentiment of the stakeholder in this interaction.",
    "x-data-class": "opinion",
    "x-master": "hub",
    "x-requirement": "FS-ACC-05"
  }
}
```

| Extension | Required | Meaning |
|---|---|---|
| `x-data-class` | Yes | One class from `data-classification-privacy-standard.md` |
| `x-master` | Yes | The master system, matching `system-of-record-matrix.yaml` |
| `x-requirement` | Where one exists | The baseline requirement the field serves |
| `x-setting` | Where the values differ by client | Marks an enumeration whose values come from settings (decision D9) |

A schema with a field that lacks `x-data-class` fails lint.

## Field mapping specification

Each connector has one mapping spec, `connectors/<system>/mapping.md`, and one code file that implements it, `mapping.ts`. The spec is reviewed by the data owner; the code is tested against it.

| Canonical field | Class | Direction | Target field | Transform | If missing or invalid | Sent? |
|---|---|---|---|---|---|---|
| `interaction.subject` | general | read | `message.subject` | Trim; cut at 200 characters | Use "(no subject)" | n/a |
| `interaction.occurredAt` | general | read | `event.start.dateTime` + `timeZone` | Convert to ISO 8601 with offset | Reject the item as `bad_data` | n/a |
| `interaction.sentiment` | opinion | write | — | — | — | **No**: class not allowed for this target |

The rows above are an example of the format, not an approved mapping.

## Rules
1. Map into the canonical model at the edge. No vendor field name appears outside its connector (CF-02).
2. Every transform is a small, named, tested function. No transform is hidden inside a query or a template.
3. Each row states what happens when the value is missing or invalid. "Silently drop" is never the answer.
4. A field is sent to a target only if the target's catalogue entry allows its data class (IA-16). The "Sent?" column records the decision.
5. Enumerations whose values are client settings (roles, sensitivity levels, status scales) are mapped by key, never by display text.
6. Identity is matched on stable IDs (Entra object ID, Dataverse record ID, drive item ID), never on names or email text alone.
7. Dates are stored in UTC and shown in the user's time zone. Business rules that speak of "days" use the client's business time zone (a setting).
8. A change to the canonical model is a change request when it changes meaning, removes a field or changes a class.

## Stop conditions
A field has no class or no master, a target would receive a class its catalogue entry does not allow, or two connectors map the same field differently.
