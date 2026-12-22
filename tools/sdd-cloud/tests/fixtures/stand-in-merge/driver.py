"""A stand-in for the SDD driver in the merge step and train tests (spec FR-62, FR-63; tasks T086, T090). Synthetic.

`seed-record F-NNN [--worktree FOLDER]`: like `sdd seed-record`, it works in the feature's worktree under SDD_HOME,
writes a review record for the newest seed in the generation log and commits it, says when every seed already has its
record, and refuses (exit 1, nothing written) when a marker file says the seed changed in more than its version. With
--worktree it works in that folder instead, which must be a merge-train folder under .sdd/trains/ on a branch
sdd-train/<train>/<n>-F-NNN, as the owner's patch (docs/proposals/seed-record-worktree.patch) makes the driver do.
With the marker file `driver-before-the-patch` in SDD_HOME, it does not know --worktree, as the driver before the
patch does not.

`status --json`: the rows in SDD_HOME/stand-in-status.json, or none.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

home = Path(os.environ["SDD_HOME"])
parser = argparse.ArgumentParser(prog="sdd")
commands = parser.add_subparsers(dest="command", required=True)
seed_record = commands.add_parser("seed-record")
seed_record.add_argument("id")
if not (home / "driver-before-the-patch").exists():
    seed_record.add_argument("--worktree")
commands.add_parser("status").add_argument("--json", action="store_true")
args = parser.parse_args()

if args.command == "status":
    rows = home / "stand-in-status.json"
    print(rows.read_text() if rows.exists() else "[]")
    sys.exit(0)

feature_id = args.id
worktree = home / ".sdd" / "worktrees" / feature_id
if getattr(args, "worktree", None):
    worktree = Path(args.worktree).resolve()
    trains = (home / ".sdd" / "trains").resolve()
    if trains not in worktree.parents:
        sys.exit(f"--worktree must be a merge-train folder under {trains}")
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=worktree, capture_output=True,
                            text=True).stdout.strip()
    if not (branch.startswith("sdd-train/") and branch.endswith(f"-{feature_id}")):
        sys.exit(f"{worktree} is not on a merge-train branch for {feature_id}")
newest = json.loads((worktree / "data/generated/log.json").read_text())["entries"][-1]["id"]
if (worktree / "data/config/seed-refused").exists():
    sys.exit(f"{feature_id}: no seed record written: data/generated/seed.json ({newest}) differs from the approved "
             "seed in more than the pack version. The product owner reviews it.")
record = f"governance/approvals/{feature_id[2:]}-sample-feature/seed-review-{newest}.yaml"
if (worktree / record).exists():
    print(f"{feature_id}: every seed has its approved review record; nothing to record")
    sys.exit(0)
(worktree / record).parent.mkdir(parents=True, exist_ok=True)
(worktree / record).write_text(f"seed: data/generated/seed.json\ngeneration: {newest}\nreviewer: claude-coordinator\n")
subprocess.run(["git", "add", "--", record], cwd=worktree, check=True)
subprocess.run(["git", "commit", "-q", "-m", f"chore({feature_id}): seed review record under WVR-SEED-01"],
               cwd=worktree, check=True)
print(f"{feature_id}: wrote and committed {record} (reviewer claude-coordinator, WVR-SEED-01)")
