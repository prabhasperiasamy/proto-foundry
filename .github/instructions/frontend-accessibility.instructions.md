---
applyTo: "apps/web/**/*.tsx,apps/web/**/*.css,packages/design-tokens/**"
---
<!-- id: A3-frontend-accessibility | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — frontend accessibility

## Purpose
Extra rules when working on files matching `apps/web/**/*.tsx,apps/web/**/*.css,packages/design-tokens/**`. Adjust the glob to your repo layout.

## Rules
1. Meet the accessibility level in the NFR spec (NFR-UX-01). A higher level is a proposal until the baseline changes.
2. Use plain, consistent wording from the spec's glossary.
3. No hard-coded text where the plan requires localisation.
4. Keyboard and screen-reader checks are part of done.

## Stop conditions
Stop and raise G01 if a task needs you to break any rule above.
