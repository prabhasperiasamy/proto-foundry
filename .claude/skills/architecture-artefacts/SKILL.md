---
name: architecture-artefacts
description: "Produce or update architecture documents and diagrams: the architecture document, conceptual and C4 context, container and component diagrams, sequence diagrams, data-flow diagrams with trust boundaries, and architecture decision records. Use it whenever a task asks for a diagram, an ADR, an architecture or design document, 'how does this flow work', or when a merged feature changes how the system is put together."
license: Proprietary
---
<!-- id: J-skill-architecture-artefacts | version: 2.7.0 | owner: architect | stage: plan,implement,converge | status: draft -->
# Architecture artefacts

## Why this matters
Diagrams and decisions kept as text beside the code get reviewed and stay true. A picture that shows something nobody approved is worse than no picture, because approvers trust it.

## When to use
- A plan needs diagrams, an ADR or a section of the architecture document.
- A merged feature changes the system-level architecture.

## Inputs
- Template `governance/templates/D10-architecture-document.md`
- Template `governance/templates/D03-adr.md`
- The feature's `spec.md` and `plan.md`
- `docs/architecture/` (system baseline) and `docs/adr/`
- `governance/semantics/integration-catalogue.yaml`

## Procedure
1. Decide the level: per feature in `specs/<feature>/architecture/`, or the system baseline in `docs/architecture/`.
2. Draw only what the approved inputs support. Diagrams are text (Mermaid) so they can be reviewed in a pull request.
3. Context and container views: name every person, system and store using glossary terms and catalogue IDs.
4. Sequence diagram per integration flow: happy path, sign-in, throttle and retry, failure (IA-17).
5. Data-flow diagram: mark each trust boundary and each data class crossing it. It feeds the threat model.
6. Write an ADR for each new choice: context, options, decision, consequences, and the requirement IDs it serves.
7. State the processing location of every component.
8. After merge, fold the feature's changes into the system baseline in the same or the next pull request.

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- A diagram never shows a component, flow or system that is not in the approved plan or catalogue.
- Label each statement Source, Assumption or Proposal.

## Output
- Mermaid diagrams, ADRs and document sections in the feature or system folder.

## Stop conditions
- A diagram would need an unapproved system or an unresolved baseline conflict to be shown as decided.

## Examples
- Good: A sequence diagram for "save an email" showing the 429 path and where the item waits.
- Bad: A target-state diagram that shows a data warehouse and SaaS products as live when the catalogue marks them not approved.
