// The gate suite's vitest configuration for shards balanced by time (sdd-cloud spec FR-59, NFR-16; task T100).
//
// The job copies this file into the checkout, at node_modules/.sdd-gate/vitest.config.mjs, where it can import vitest
// and the repository's own configuration (the line marked REPOSITORY CONFIG is filled in then). It runs the suite with
// `--config` naming that copy, so vitest takes the repository's configuration unchanged and only its sequencer from
// here. node_modules is ignored by git, so the checkout stays clean for the tests that check it.
//
// vitest's own --shard split gives each shard the same number of files, in an order set by a hash of each path. F-037's
// first suite (11 Dec 2026) put four of the five slowest files in one shard: 7,112 s of test files there, 911 s in
// another. This sequencer gives each shard about the same seconds instead, from the times of earlier suites, which the
// task finds in the file named by SDD_GATE_TIMINGS ({ "path/to/file.test.ts": seconds, ... }). A file with no time yet
// counts as the median time. Every task computes the same split, because it depends only on the files and the times.
import { readFileSync } from "node:fs";
import { relative } from "node:path";
import { mergeConfig } from "vitest/config";
import { BaseSequencer } from "vitest/node";
// REPOSITORY CONFIG

function readSeconds() {
  try {
    return JSON.parse(readFileSync(process.env.SDD_GATE_TIMINGS, "utf8"));
  } catch {
    return {};
  }
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted.length ? sorted[Math.floor(sorted.length / 2)] : 1;
}

class TimeBalancedSequencer extends BaseSequencer {
  seconds = readSeconds();

  timed(files) {
    const typical = median(Object.values(this.seconds));
    return files.map((spec) => {
      const name = relative(this.ctx.config.root, spec.moduleId);
      return { spec, name, seconds: this.seconds[name] ?? typical };
    }).sort((a, b) => b.seconds - a.seconds || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  }

  // Longest file first, each to the shard with the fewest seconds so far (ties: the lowest shard).
  async shard(files) {
    const { index, count } = this.ctx.config.shard;
    const totals = new Array(count).fill(0);
    const mine = [];
    for (const item of this.timed(files)) {
      const least = totals.indexOf(Math.min(...totals));
      totals[least] += item.seconds;
      if (least === index - 1) mine.push(item.spec);
    }
    return mine;
  }

  // Longest first, so the slowest file starts at once instead of last. With projects, vitest's own order.
  async sort(files) {
    if (new Set(files.map((spec) => spec.project.name)).size > 1) return super.sort(files);
    return this.timed(files).map((item) => item.spec);
  }
}

const loaded = typeof repositoryConfig === "function" ? undefined : repositoryConfig;

export default async (environment) => mergeConfig(
  loaded ?? (await repositoryConfig(environment)),
  { test: { sequence: { sequencer: TimeBalancedSequencer } } },
);
