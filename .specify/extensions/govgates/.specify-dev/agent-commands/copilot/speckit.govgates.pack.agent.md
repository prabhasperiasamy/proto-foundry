---
description: Prepare the gate pack from F15 for human review. Never approves.
---


<!-- Extension: govgates -->
<!-- Config: .specify/extensions/govgates/ -->
<!-- id: H-govgates-pack | version: 2.0.0 | owner: tech-lead -->
## Rules
Fill `governance/packs/<feature>/G#-pack.md` from the F15 template. Include file hashes from
`check_gate.py --hash <files>`. End with: "Waiting for human decision on G#." 

## Stop conditions
Always stop after writing the pack. Never write or edit an approval record.