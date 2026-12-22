# govgates — Spec Kit extension
Install: `specify extension add --dev ./speckit-extension-govgates`.
Hooks run as agent instructions inside the stage commands, so they are **guidance**; the same checks run in CI (`sdd-gates.yml`) where they are **enforced**.
After install, confirm hooks are registered in `.specify/extensions.yml` and appear in the generated stage commands.
