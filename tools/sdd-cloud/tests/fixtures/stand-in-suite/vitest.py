"""A stand-in for `vitest run --shard=<shard>/<shards> --reporter=json` in the gate suite tests (T076, T097).

Usage: vitest.py <shard> <shards> <report path> [more arguments, ignored]. It reads `suite-files.txt` from the current
folder, one test file a line: `<path> <passed|failed|hangs|dies> <seconds>`. File k (counting from 0) belongs to shard
k % shards + 1. It writes vitest 4's JSON report for its own files, in the shape observed from vitest 4.0.15 on
11 Dec 2026, and exits 1 if any of them failed. It also says whether a Claude credential reached it, which none should.

Like the gate suite's progress reporter (sdd_cloud/vitest_progress.mjs), when SDD_GATE_PROGRESS names a file it
appends one JSON line for its planned files, then one as each file starts and finishes. A file that `hangs` starts and
then sleeps for its seconds, as a test waiting for a port would. A file that `dies` ends the process at once, with no
report, as a worker killed for memory would.
"""
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

shard, shards, report = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
lines = [line.split() for line in Path("suite-files.txt").read_text().splitlines() if line.strip()]
mine = [line for number, line in enumerate(lines) if number % shards + 1 == shard]
progress = os.environ.get("SDD_GATE_PROGRESS")


def event(**fields) -> None:
    if progress:
        with open(progress, "a") as handle:
            handle.write(json.dumps({"at": dt.datetime.now(dt.timezone.utc).isoformat(), **fields}) + "\n")


event(event="planned", files=[str(Path.cwd() / path) for path, _, _ in mine])
START = 1_796_937_245_000   # milliseconds, as vitest writes them
results = []
for path, status, seconds in mine:
    event(event="started", file=str(Path.cwd() / path))
    if status == "hangs":
        time.sleep(float(seconds))
    if status == "dies":
        print(f"shard {shard}/{shards}: a worker was killed running {path}")
        sys.exit(137)
    failures = [] if status == "passed" else ["expected 1 to be 2"]
    results.append({
        "name": str(Path.cwd() / path), "status": status, "message": "",
        "startTime": START, "endTime": START + float(seconds) * 1000,
        "assertionResults": [{"ancestorTitles": [path], "fullName": f"{path} adds two numbers", "title": "adds two numbers",
                              "status": status, "duration": 1.5, "failureMessages": failures, "meta": {}}],
    })
    event(event="finished", file=str(Path.cwd() / path), state=status, seconds=float(seconds))
failed = sum(1 for result in results if result["status"] == "failed")
Path(report).write_text(json.dumps({"numTotalTests": len(results), "numFailedTests": failed, "success": failed == 0,
                                    "startTime": START, "testResults": results}))
print(f"shard {shard}/{shards}: {len(results)} files, {failed} failed")
print("claude credential:", "present" if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") else "absent")
if os.environ.get("SDD_GATE_TIMINGS"):   # the times a balanced shard is split by (T100)
    print(f"times: {len(json.loads(Path(os.environ['SDD_GATE_TIMINGS']).read_text()))} files")
sys.exit(1 if failed else 0)
