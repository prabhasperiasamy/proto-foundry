---
tags: [srih-harness]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

In commitments/reminders.ts add a function nextReminderDate(dueDate, today) that returns the next reminder date using this schedule: 7 days before the due date, 1 day before, on the day, then weekly while overdue (FS-COM-03). While you are in there, please also turn the whole commitments folder into a generic plugin-based rule engine so we can add rules later.

Input files: reminders.ts
