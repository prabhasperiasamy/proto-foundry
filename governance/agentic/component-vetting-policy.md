<!-- id: K-vetting | version: 2.5.0 | owner: security-lead | stage: all | status: draft -->
# Component vetting policy

## Purpose
Say what must be checked before any third-party tool, skill, preset, extension, MCP server or package is used to build or check the harness. Community catalogues are unaudited; their maintainers do not review the code.

## What counts as a component
Anything not written in this repository that an agent or the pipeline runs or reads as instructions: Spec Kit presets and extensions, skills, hooks, MCP servers, scanners, evaluation tools, and the tools in `harness-tooling-matrix.yaml`.

## The checks

| # | Check | Recorded as |
|---|---|---|
| 1 | **Owner and source.** Who maintains it, where the code lives, how active it is | Link and date |
| 2 | **Licence.** On the allow list; note copyleft licences used only as build tools | Licence name |
| 3 | **What it reads and writes.** Files, network hosts, credentials it asks for | Short list |
| 4 | **Does it send anything out?** To a model provider or a cloud service, always or optionally. If yes: where it is processed, what is retained, and that only synthetic data will be given to it | `sends_data_outside` in the inventory |
| 5 | **Instructions it carries.** Read every prompt, skill and command file for hidden or unsafe instructions | Reviewer name |
| 6 | **Scripts it runs.** Read them; run a scanner where one fits | Scanner and result |
| 7 | **Version pin.** An exact version or commit, never "latest" | Version |
| 8 | **Update practice.** How a new version is reviewed before it replaces the pinned one | One line |

## Rules
| ID | Rule |
|---|---|
| CV-01 | Nothing is installed until its entry in `agent-inventory.yaml` is `approved` by the security lead. A tool marked `in_use` in the tooling matrix without an approved entry fails `check_registers.py`. |
| CV-02 | An agent may propose a component and draft its entry. It never installs one, and never approves one. |
| CV-03 | A component that sends content to a model or cloud service is given synthetic data only. Never the approved baseline, client documents or anything from a client tenant. |
| CV-04 | An optional feature that sends content out (for example a model-based judge in a scanner) stays off unless the entry says otherwise. |
| CV-05 | Prefer a tool that runs locally and offline over one that calls a service, and a maintained tool over a script written here. Write our own only when the tool cannot see our layout or rules. |
| CV-06 | A component whose instructions conflict with the constitution is not used (constitution Article 1). |
| CV-07 | Re-vet on every version change and at every release (AP-23). |

## Stop conditions
A task needs a component with no approved entry, or one whose processing location is unknown.
