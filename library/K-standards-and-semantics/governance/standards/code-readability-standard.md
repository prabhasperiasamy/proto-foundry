<!-- id: K-std-readability | version: 2.7.0 | owner: tech-lead | stage: implement,review | status: draft -->
# Code readability standard (pair development)

## Purpose
This product is built by a human developer and an agent working as a pair. The human must be able to read, explain and change every line. Code that works but that the human cannot follow is not done.

All values are **Proposed**; the tech lead confirms them at G1.

## The test
> Could a developer who did not write this code explain what it does, and why, after one careful read?

If the answer is no, simplify the code before adding a comment.

## Rules

### Keep it simple
| ID | Rule |
|---|---|
| RD-01 | Write the most direct code that passes the test. No speculative options, hooks or layers "for later". |
| RD-02 | Add an abstraction (a base class, a generic helper, a factory) only when three real uses exist. Until then, repeat the few lines. |
| RD-03 | One function does one job. Target 40 lines or fewer; a longer function needs a reason in the pull request. |
| RD-04 | One file has one subject. Target 300 lines or fewer. |
| RD-05 | Nest no deeper than three levels. Return early instead of wrapping the rest of the function in an `if`. |
| RD-06 | Keep the number of branches low (cyclomatic complexity 10 or less). Split a function before it gets there. |
| RD-07 | A function takes four parameters or fewer. Beyond that, pass one named object. |
| RD-08 | No clever code: no nested ternaries, no chained one-liners that need decoding, no bit tricks, no reliance on operator precedence. |
| RD-09 | Prefer plain functions and plain data. Use a class only where it holds state that changes. |
| RD-10 | Prefer the language and the approved libraries over a new utility. Do not rewrite what the platform already does. |

### Name things so they need no comment
| ID | Rule |
|---|---|
| RD-11 | Use the business term and `code_name` from `governance/harness/glossary.yaml`. Never invent a synonym. |
| RD-12 | Names say what a thing is or does: `findOverdueCommitments`, not `process` or `handleData`. |
| RD-13 | No abbreviations except those in the glossary and common ones (`id`, `url`, `api`). |
| RD-14 | Booleans read as a yes/no question: `isRestricted`, `hasExportRight`. |
| RD-15 | No magic values. Give a number or string that carries meaning a named constant, with its unit: `STALE_AFTER_DAYS = 60`. |

### Comment the why
| ID | Rule |
|---|---|
| RD-16 | Every file starts with a short comment: what this file is for and which requirement IDs it serves. |
| RD-17 | Every exported function, type and component has a doc comment: what it does, its inputs and outputs, and what it throws or returns on failure. |
| RD-18 | Inside a function, comment **why**, not what: a business rule (cite its ID), a platform limit, a security reason, a non-obvious order of steps. |
| RD-19 | Do not comment what the code already says. Do not leave commented-out code, or notes about the conversation that produced the code. |
| RD-20 | A `TODO` names an owner and a task or issue ID. A bare `TODO` fails review. |

### Types and errors
| ID | Rule |
|---|---|
| RD-21 | TypeScript runs in strict mode. No `any`; no `@ts-ignore` without a comment giving the reason and an issue ID. |
| RD-22 | Exported functions state their return type. |
| RD-23 | Handle errors where something useful can be done; otherwise let them rise to one handler. Never swallow an error silently. |
| RD-24 | Error text for users follows NFR-UX-10: what happened and what to do next. Error text for logs carries the correlation ID and no personal data. |

### Tests are documentation
| ID | Rule |
|---|---|
| RD-25 | A test name states the behaviour and the requirement ID: `fs_com_02 marks a commitment overdue the day after its due date`. |
| RD-26 | A test reads as arrange, act, assert, with no logic of its own (no loops or conditions that hide what is checked). |

### Small steps the pair can review
| ID | Rule |
|---|---|
| RD-27 | One task per commit. Target 400 changed lines or fewer per pull request, not counting generated files. |
| RD-28 | No unrequested refactor, rename or reformat mixed into a task. Propose it as its own task. |
| RD-29 | Every pull request has a "How to read this change" note: the order to read the files in, and the one or two decisions worth a second look. |
| RD-30 | The human on the pair ticks "I can explain this change" in the pull request. An agent never ticks it. |
| RD-31 | Generated code (clients from OpenAPI, solution exports) lives in a clearly named folder, is never edited by hand, and is excluded from the size targets. |

## How this is enforced
| Control | Where |
|---|---|
| Lint rules for RD-03 to RD-08, RD-21, RD-22 | ESLint config (starter in the `readable-code` skill). The tech lead adds it to the product repo and to CI at G3; until then this is checked by the reviewer |
| Formatting | Prettier; never argued in review |
| Readability review | E06 code review, against these rule IDs |
| Human confirmation (RD-30) | Pull request template; gate `GTE-READ-01` |

RD-01, RD-02, RD-11 to RD-20 and RD-28 cannot be checked by a tool. They are **advisory** for the agent and are checked by the reviewer and the human on the pair.

## Stop conditions
The simplest code that meets the task would break a size or complexity target and you cannot see a clean split: stop and ask the human on the pair rather than adding an abstraction.
