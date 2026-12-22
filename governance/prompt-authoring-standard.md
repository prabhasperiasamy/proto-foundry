# Prompt authoring standard

Every prompt asset in this library must have these parts. `tools/review_library.py` checks for them.

| Section | Why |
|---|---|
| **Header block** — id, version, owner, stage, status | Traceable and versioned like code |
| **Purpose** | One sentence on what it is for |
| **Inputs** | The approved files it may read, by path |
| **Rules / boundaries** | What it must and must not do |
| **Stop conditions** | When the agent must stop and hand to a person |
| **Output** | Exact files and format it produces |
| **Human gate** | Which gate this feeds and who approves |

Path rules (A3) and stage overlays (C) only need **Rules** and **Stop conditions**; they inherit the rest from A1 and the core Spec Kit command. Fill-in artifact templates (C templates, D, F) are not prompts.

## Writing rules
1. Plain words. Say "must" for rules and "should" for preferences.
2. Point to files; do not paste requirement text into prompts (it goes stale).
3. One role per prompt. A builder prompt never also approves.
4. Every rule an agent must never break also needs an enforcement entry in folder H. If it can't be enforced, mark it **advisory** in the prompt.
5. No secrets, client names or live URLs inside prompts.
6. Keep each prompt under about 150 lines; move detail to referenced files.
