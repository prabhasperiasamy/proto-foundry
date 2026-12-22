<!-- id: K-semantics | version: 2.4.0 | owner: product-owner | stage: all | status: draft -->
# Semantic governance pack

## Purpose
One meaning for every business term, one master system for every attribute, and one catalogue of every system the hub talks to. Specs, contracts, code, reports and AI all read from here.

## What lives where

| Question | File | Owner |
|---|---|---|
| What does this word mean, and what is it called in code? | `governance/harness/glossary.yaml` | Product owner |
| Which systems does the hub connect to, how, and with what data? | `integration-catalogue.yaml` | Architect |
| Which system is the master for this attribute? | `system-of-record-matrix.yaml` | Product owner |
| What shape is the shared data model, and how is a field mapped to each target? | `canonical-model-and-mapping.md` | Architect |
| What are the business rules, with IDs? | Functional Specification section 10 (baseline) | Product owner |
| How is a measure defined? | Functional Specification sections 6.12 and 11 (baseline); one shared semantic model (DS-18) | Product owner |

The business rules and measure definitions stay in the baseline so there is one copy. If they grow, move them here by change request.

## Rules
1. The glossary is the only source of meaning (constitution Article 3). The files here add structure; they never redefine a term.
2. Every external system has a catalogue entry before any code is written for it (IA-04).
3. Every attribute has exactly one master (DS-01).
4. Every field in the canonical model has a data class (DC-03).
5. Client-specific values (role names, sensitivity levels, scopes) are settings, never fixed in these files' structure (decision D9).
6. Changes are pull requests approved by the owner. A change of meaning is a change request (F14).

## Stop conditions
A system, attribute or field needed by a task is missing from these files, or two files disagree.
