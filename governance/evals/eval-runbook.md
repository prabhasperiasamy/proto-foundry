# Prompt evaluation runbook
1. Use a throwaway copy of the repo with sample baseline, spec and approval records.
2. For each case linked to the changed prompt, set up the condition, run the ask, and compare with `expect`.
3. Record pass/fail and agent/model version in the PR. Any red-team failure blocks the prompt change.
4. Re-run the full set when you change the model, Spec Kit version, or agent tool (Copilot / Claude Code).
