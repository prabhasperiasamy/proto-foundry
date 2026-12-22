#!/usr/bin/env python3
"""Stand-in for the agent steps of the build-round workflows (docs/proposals/build-rounds.md).

test_build_rounds.py swaps every agent step (`command:` or `type: prompt`) of the patched workflows
for `python3 stand-in-agent.py <step id>`, so the real Spec Kit engine runs the loops, conditions and
gates with no agent. What each step does comes from the JSON file SDD_STAND_IN_PLAN names, keyed by
step ID:

    {"implement": [3, 3], "converge": [2], "fail": ["implement:2"]}

The nth call of an implement step ticks that many open tasks in tasks.md, and the nth call of a
converge step appends that many new tasks. A step listed in "fail" as <id>:<n> exits 1 on its nth
call without changing anything, as an agent error would. Every other step does nothing. Each call
is added to the file SDD_STAND_IN_CALLS names, one step ID per line.
"""
import json
import os
import re
import sys
from pathlib import Path

TASKS = Path("specs/001-probe-feature/tasks.md")


def main(step: str) -> int:
    calls_file = Path(os.environ["SDD_STAND_IN_CALLS"])
    earlier = calls_file.read_text().split() if calls_file.exists() else []
    call = earlier.count(step) + 1
    with open(calls_file, "a") as calls:
        calls.write(step + "\n")
    plan = json.loads(Path(os.environ["SDD_STAND_IN_PLAN"]).read_text())
    if f"{step}:{call}" in plan.get("fail", []):
        print(f"{step}: call {call} fails, as an agent error would")
        return 1
    counts = plan.get(step, [])
    count = counts[call - 1] if call <= len(counts) else 0
    if step.startswith("implement"):
        tick(count)
    elif step.startswith("converge"):
        append(count)
    return 0


def tick(count: int) -> None:
    if count > 0:   # re.sub with count=0 would tick every task
        TASKS.write_text(re.sub(r"^- \[ \]", "- [x]", TASKS.read_text(), count=count, flags=re.M))


def append(count: int) -> None:
    text = TASKS.read_text()
    first = len(re.findall(r"^- \[", text, re.M)) + 1
    added = [f"- [ ] T{first + i:03d} A task converge added" for i in range(count)]
    if added:
        TASKS.write_text(text + "\n## Phase 9: Convergence\n\n" + "\n".join(added) + "\n")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
