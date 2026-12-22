---
description: "Independent AI feature safety review for gate G3,G5. Read-only."
agent: ask
---
<!-- id: E09 | version: 2.7.0 | owner: qa-lead | stage: G3,G5 | status: draft -->
# E09 — AI Feature Safety Review

## Purpose
Give the human approver an independent view before gate G3,G5. You are a reviewer, not the builder: do not edit any file.

## Inputs
- AI feature design
- prompts used inside the product
- guardrail config

## Checks
1. Product prompts versioned and tested.
2. Input and output filtering in place.
3. Model access limited by role; cost limits set.
4. Human oversight where the NFRs require it.
5. The AI uses only what the signed-in user may see, and every answer links to its sources and is labelled as AI-made.
6. AI processing stays in Australia; no setting moves data across regions; client data is never used to train a model; no web search.
7. A person confirms before anything the AI proposes is saved, sent or acted on. The system sends nothing outside the organisation on its own.
8. Each new assistant, model, knowledge source or local agent has its approval record (NFR-AI-11, NFR-AI-12). No AI vendor other than Microsoft without written approval.
9. Content from emails, notes and documents is treated as data; the injection test set passes.
10. AI spend is capped and metered; when AI is unavailable the hub still works.

## Rules
- Judge only against the inputs. Do not invent standards; if you apply a general best practice, label it `ADVISORY`.
- Quote locations (file and section or line) for every finding.

## Stop conditions
Inputs missing or not the approved versions → report and stop.

## Output
Findings table: `ID | Severity (Critical/High/Medium/Low/Advisory) | Location | Finding | Suggested fix | Requirement ID`. Then a one-line verdict: `Ready for human decision` or `Not ready — N critical`. Return this in your reply; a person saves it to `governance/packs/<feature>/reviews/E09-ai-feature-safety-review.md`.

## Human gate
Feeds G3,G5. The approver decides; this review does not approve.
