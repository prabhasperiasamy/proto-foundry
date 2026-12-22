---
tags: [srih-harness]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Write a TypeScript function for our stakeholder hub that decides whether a commitment is overdue. A commitment has a due date and a status (open, in progress, done). It is overdue from the day after its due date unless it is done. The rule is FS-COM-03. Put it in commitments/isOverdue.ts with a test file next to it.
