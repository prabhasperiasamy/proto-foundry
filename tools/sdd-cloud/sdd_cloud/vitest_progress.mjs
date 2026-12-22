// The gate suite's progress reporter for vitest 4 (sdd-cloud spec FR-59, FR-60; task T097).
//
// A gate suite shard adds this reporter to its own (`--reporter=<this file>`) and names a file in SDD_GATE_PROGRESS.
// The reporter appends one JSON line to that file for each of:
// - "planned": the files this shard will run, asked of vitest's own sequencer, so the list is the shard's;
// - "started" and "finished": each file, as it starts and ends, with its state and seconds.
// The task uploads what it has every minute (sdd_cloud/gate_suite.py), so a shard that hangs or is killed still says
// what it ran, what was running, and which files never ran. It writes nothing else and never fails the run: an error
// here would only cost the progress lines, never a test result.
import { appendFileSync } from "node:fs";

const PROGRESS_FILE = process.env.SDD_GATE_PROGRESS;

function write(event) {
  if (!PROGRESS_FILE) return;
  try {
    appendFileSync(PROGRESS_FILE, JSON.stringify({ at: new Date().toISOString(), ...event }) + "\n");
  } catch {
    // The progress file is evidence about the run, not part of it.
  }
}

export default class GateSuiteProgress {
  onInit(vitest) {
    this.vitest = vitest;
  }

  async onTestRunStart(specifications) {
    // vitest passes every file here; the shard's own share is what its sequencer gives for the --shard option.
    let planned = specifications;
    try {
      if (this.vitest?.config?.shard) {
        const Sequencer = this.vitest.config.sequence.sequencer;
        planned = await new Sequencer(this.vitest).shard([...specifications]);
      }
    } catch {
      planned = specifications;
    }
    write({ event: "planned", files: planned.map((specification) => specification.moduleId) });
  }

  onTestModuleStart(testModule) {
    write({ event: "started", file: testModule.moduleId });
  }

  onTestModuleEnd(testModule) {
    const milliseconds = testModule.diagnostic()?.duration ?? 0;
    write({ event: "finished", file: testModule.moduleId, state: testModule.state(),
            seconds: Math.round(milliseconds / 100) / 10 });
  }
}
