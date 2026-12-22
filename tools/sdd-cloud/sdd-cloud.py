#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.4", "google-cloud-storage==3.17.3", "google-cloud-run==0.16.3"]
# ///
"""sdd-cloud: run the SDD driver's feature stages as cloud jobs (tools/sdd-cloud/docs/spec.md).

    tools/sdd-cloud/sdd-cloud.py run F-NNN     send the feature's next stage to the cloud
    tools/sdd-cloud/sdd-cloud.py pull F-NNN    bring the finished stage back
    tools/sdd-cloud/sdd-cloud.py decide F-NNN approve|reject <gate> [-m ...] [--by ...] [--no-run]
                                               record a gate decision, then send the next stage
    tools/sdd-cloud/sdd-cloud.py records F-NNN <files>   commit the owner's records in the worktree
    tools/sdd-cloud/sdd-cloud.py audit [F-NNN]           the driver's and the jobs' audit events
    tools/sdd-cloud/sdd-cloud.py lease break F-NNN       give a stuck feature back (asks first)
    tools/sdd-cloud/sdd-cloud.py hold|release|cancel F-NNN
                                               stop or allow automatic next runs; cancel a run
    tools/sdd-cloud/sdd-cloud.py pictures check F-NNN [--script NAME]
                                               at the pr gate: compare the laptop's pictures with the cloud's
    tools/sdd-cloud/sdd-cloud.py image build   build the job image in Cloud Build and run
                                               terraform plan; you apply (--dry-run to preview)

Like tools/sdd.py, this is a uv script: uv installs the pinned dependencies above on first use,
in the launcher's own environment, never on the agent's PATH (ADR-SDDC-05). The owner's project
and bucket come from SDD_CLOUD_PROJECT and SDD_CLOUD_BUCKET.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # the sdd_cloud package beside this file

from sdd_cloud.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
