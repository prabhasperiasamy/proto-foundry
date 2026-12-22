# Prompt change control

Prompts are production assets. Treat a prompt change like a code change.

1. Raise a pull request that edits the prompt and bumps its version in `PROMPT-REGISTRY.yaml` (major = behaviour change, minor = new rule, patch = wording).
2. Run the evaluation cases in `governance/evals/eval-cases.yaml` (`I-prompt-evaluation/` in the library) linked to that prompt. Attach results to the PR.
3. The prompt owner (registry `owner`) approves. Changes to A1, A4, A5, B08 or any folder-H file also need the security lead.
4. A changed constitution or system prompt does **not** silently apply to approved artifacts. Record in the decision log which open features must be re-checked.
5. Retired prompts stay in git history; mark `status: retired` in the registry.
