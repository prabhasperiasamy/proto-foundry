"""A stand-in for `npm run generate` in the merge step tests (spec FR-62; task T086). Synthetic.

Like the real generator, it reads the pack version from the pack settings and writes the seed and the generation
log under data/generated/. A seed regenerated for a new pack version takes the next generation id after the
log's last entry, so the id follows whichever log the step starts from. Marker files in data/config/ make it fail,
or write outside the generated folder, for the tests of those cases.
"""
import json
import sys
from pathlib import Path

if Path("data/config/generation-fails").exists():
    print("stand-in generator: a pack check failed (synthetic)", file=sys.stderr)
    sys.exit(1)
if Path("data/config/generation-writes-outside").exists():
    Path("docs/stray.md").write_text("written by the stand-in generator outside data/generated/\n")

version = json.loads(Path("data/config/pack.json").read_text())["packVersion"]
log_file = Path("data/generated/log.json")
log = json.loads(log_file.read_text()) if log_file.exists() else {"entries": []}
if not log["entries"] or log["entries"][-1]["packVersion"] != version:
    generation_id = f"GEN-{len(log['entries']) + 1}"
    log["entries"].append({"id": generation_id, "packVersion": version, "by": "the stand-in generator"})
    log_file.parent.mkdir(parents=True, exist_ok=True)
    log_file.write_text(json.dumps(log, indent=2) + "\n")
    Path("data/generated/seed.json").write_text(json.dumps({"packVersion": version, "generationId": generation_id}) + "\n")
print(f"stand-in generator: pack {version}")
