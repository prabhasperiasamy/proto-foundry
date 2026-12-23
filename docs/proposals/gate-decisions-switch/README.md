# Gate decisions by an agent: one switch per product

**Decision (owner, 23 December 2026):** "I want to let the agent continue to do it with every product build.
may be we make it one single configuration to decide for each product run."

## What changes

The shell hook `guard_bash.py` keeps blocking `sdd wave-check`, `reset`, `rebind` and `constitution --skip`
for every agent. For `sdd approve`, `reject`, `merge` and `mark-merged` it now reads the product's own
`agent.env` (a seeded file: the product writes it) and allows them only where that file names the
delegation record that permits them:

```
SDD_GATE_DECISIONS_BY_AGENT=DLG-001
```

No line, or an empty value, keeps the library default: a person decides. The value is the delegation
record's id, so the allowance is traceable to constitution Article 2.1 and `governance/decisions/`.

Until now the engine and the library carried the strict rule, and the first product carried a relaxed copy
from 5 December 2026 (commit 218a15d6527 there), which `engine-manifest.yaml` lists as adapted. With the
switch, one hook serves every product and `guard_bash.py` becomes a verbatim engine file.

## Files here

- `guard_bash.py`: the hook with the switch. Goes to `.claude/hooks/guard_bash.py` and to
  `library/H-enforcement-configs/claude-code/.claude/hooks/guard_bash.py` (the two were identical).
- `test_hooks.py`: the hook tests with two new cases (`..._lets_the_agent_record_gate_decisions`,
  `..._empty_delegation_value_keeps_the_default`). Goes to `governance/scripts/test_hooks.py` and to
  `library/H-enforcement-configs/governance-scripts/test_hooks.py` (also identical before).

Observed 23 December 2026 on a scratch copy: the 14 cases of the new behaviour pass (strict without the
line, allowed with it, the four always-a-person commands blocked either way, an empty value strict);
pyflakes clean. The files under `.claude/` and `governance/scripts/` are human-owned, so an agent cannot
put them in place; the owner copies them (commands in the owner's message of 23 December).

## In a product

The product's `agent.env` gets the line above with its own delegation record id. The product receives the
hook through `sdd-engine upgrade` at the next engine release, not by hand: a hand copy of a verbatim file
is what `.sdd-engine.lock` is there to catch.
