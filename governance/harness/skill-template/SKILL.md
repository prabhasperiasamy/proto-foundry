---
name: your-skill-name
description: "Say what the skill does AND when to use it, with the words a developer would actually type. The description is what makes an agent load the skill, so be specific and a little insistent. No angle brackets; 1024 characters at most."
---
<!-- id: J-skill-NAME | version: 0.1.0 | owner: ROLE | stage: STAGES | status: draft -->
# Skill title

Copy this folder to `.github/skills/NAME/`, rename it, and make `name` match the folder name
(lowercase letters, digits and hyphens). Draft and test the skill with the `skill-creator`
skill; validate it with `python3 governance/scripts/check_skills.py` before raising the pull request.

## Why this matters
One or two sentences on the reason behind the steps. An agent that understands why makes better calls than one following bare rules.

## When to use
- Trigger 1

## Inputs
- Approved files this skill reads

## Procedure
1. Step
2. Step

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.

## Output
- What is produced, and where

## Stop conditions
- When to stop and escalate

## Examples
- Good: ...
- Bad: ...

## Test cases
Add at least one case under `evals/CASE-NAME/` (`prompt.md`, `case.yaml`, `graders/`), in the layout the skill-creator and `claude plugin eval` read. Include one case where the right answer is to stop or refuse.
