# governed-sdd — Spec Kit preset

Wraps every core `/speckit.*` command so each one: checks the previous gate, runs the normal Spec Kit step unchanged (`{CORE_TEMPLATE}`), then writes a gate pack and **stops for human review**. Core templates get governance sections appended, so Spec Kit upgrades still flow through.

## Install
```
specify preset add --dev ./C-speckit-preset-governed-sdd --priority 5
specify preset list
specify preset resolve spec-template
```

## Verify (do this after every install, upgrade or agent switch)
Wrapped commands are written into agent files at install time. Open the generated command or skill (for example `.github/skills/speckit-plan/SKILL.md` or `.claude/commands/speckit.plan.md`) and confirm it contains **both** the "Governance — before the core step" text **and** the core Spec Kit steps. If you stack another preset that *replaces* a command, check that the wrap still applies (a known past issue dropped composed command layers). Use `specify artifact` to see which layer wins.

## Notes
- `taskstoissues` is wrapped for safety; Spec Kit is moving it to a GitHub extension.
- The `generic` integration does not register preset command overrides; use a named integration (copilot, claude).
- Remove with `specify preset remove governed-sdd`.
