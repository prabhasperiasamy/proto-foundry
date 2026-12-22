---
applyTo: "**/*.ts,**/*.tsx,**/*.js,**/*.jsx,**/*.cs,**/*.py"
---
<!-- id: A3-code-readability | version: 2.4.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — code readability (pair development)

## Purpose
Extra rules when working on files matching `**/*.ts,**/*.tsx,**/*.js,**/*.jsx,**/*.cs,**/*.py`. A human developer builds this product with you and must be able to read, explain and change every line. The detail is in `governance/standards/code-readability-standard.md` (rules `RD-`). Adjust the glob to your repo layout at G3.

## Rules
1. Write the most direct code that passes the test. No speculative options, layers or abstractions; add an abstraction only at the third real use (RD-01, RD-02).
2. Small units: a function does one job in about 40 lines or fewer; a file has one subject in about 300 lines or fewer; nest no deeper than three levels; return early (RD-03 to RD-05).
3. No clever code: no nested ternaries, dense one-liners or tricks that need decoding (RD-08).
4. Name things with glossary terms so they need no comment. Booleans read as questions. No magic values (RD-11 to RD-15).
5. Start every file with a short comment saying what it is for and which requirement IDs it serves (RD-16).
6. Give every exported function, type and component a doc comment (RD-17).
7. Inside a function, comment why, not what: the business rule and its ID, a platform limit, a security reason (RD-18).
8. No commented-out code, no bare `TODO`, no notes about the conversation that produced the code (RD-19, RD-20).
9. Strict types. No `any`; state the return type of exported functions (RD-21, RD-22).
10. Do the task and nothing else. No unrequested refactor, rename or reformat (RD-28).
11. End each task with a "How to read this change" note for the pull request (RD-29).

## Stop conditions
Stop and raise G01 if the simplest code would break a size or complexity target and you cannot see a clean split. Ask the human on the pair; do not add an abstraction to hide it.
