---
name: readable-code
description: "Write and change source code so the human developer on the pair can read, explain and maintain every line. Use this skill for EVERY code change in this repository: new functions, components, services, connectors, tests, bug fixes and refactors, in TypeScript, React or any other language, even when the task does not mention readability. Covers simple direct code, glossary names, file headers and doc comments, comments that say why, small reviewable changes, and the 'How to read this change' note for the pull request."
license: Proprietary
---
<!-- id: J-skill-readable-code | version: 2.5.0 | owner: tech-lead | stage: implement | status: draft -->
# Readable code (pair development)

## Why this matters
A person and an agent build this product together, and the person stays accountable for it. Code that works but that they cannot follow cannot be safely reviewed, fixed at 2 am or handed to the next developer. Simple code is also where access and privacy mistakes are easiest to see.

## When to use
- Writing or changing any source file.
- Preparing a pull request for the human developer to read.

## Inputs
- `governance/standards/code-readability-standard.md` (rules `RD-`)
- `governance/harness/glossary.yaml`
- The task and its requirement IDs
- `assets/eslint-readability.config.mjs` (starter lint rules; the tech lead owns the live config)

## Procedure
1. Read the task. Say in one sentence what the code must do. If you cannot, stop and ask.
2. Write the failing test first, named for the behaviour and the requirement ID (RD-25).
3. Write the most direct code that passes. Use glossary names. No options or layers the task did not ask for (RD-01, RD-02).
4. Read it back as the human would. Split any function over about 40 lines or nested deeper than three levels. Replace any line that needs decoding (RD-03 to RD-08).
5. Add the file header and doc comments. Inside functions, comment only the why: a business rule and its ID, a platform limit, a security reason (RD-16 to RD-18).
6. Remove commented-out code, bare TODOs and any note about how the code was produced (RD-19, RD-20).
7. Run lint, type check and tests. Fix the code, never the rule.
8. Write the "How to read this change" note: the order to read the files in, and the one or two decisions worth a second look (RD-29).

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Simplify before you comment. A comment never excuses code that is hard to follow.
- Never tick "I can explain this change"; only the human developer does (RD-30).

## Output
- The code and tests.
- A "How to read this change" note for the pull request.

## Stop conditions
- The simplest code breaks a size or complexity target and no clean split is visible: ask the human on the pair.

## Examples
- Good: `isOverdue(commitment, today)` with a comment citing the business rule ID for the grace period.
- Bad: A generic `RuleEngine<T>` with a plugin registry, written for one rule.
