---
name: speckit-govgates-pack
description: Prepare the gate pack from F15 for human review. Never approves.
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: github-spec-kit
  source: govgates:commands/pack.md
---

<!-- id: H-govgates-pack | version: 2.0.0 | owner: tech-lead -->
## Rules
Fill `governance/packs/<feature>/G#-pack.md` from the F15 template. Include file hashes from
`check_gate.py --hash <files>`. End with: "Waiting for human decision on G#." 

## Stop conditions
Always stop after writing the pack. Never write or edit an approval record.