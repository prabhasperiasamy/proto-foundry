"""The Cloud Run vCPU budget (tasks T080; spec FR-36, FR-59, FR-63; NFR-16).

Cloud Run counts every running task's vCPU against one quota for the project in the region. The
owner's is 200 vCPU (22 Dec 2026), below the 296 the plan's worst case needs: 10 heavy stage slots at
8 vCPU, plus 3 gate suites of 9 tasks at 8 vCPU, which start with no slot. With `vcpu: {max: ...}`
in sdd-cloud.yaml, nothing starts unless what runs plus what it needs stays within `max`:
- a heavy stage needs `heavy` (Terraform's heavy_cpu); a light stage or a coordinator job needs
  `light` (light_cpu, which sizes sdd-coordinate too);
- a gate suite needs its tasks, gate_suite.shards + 1, at `heavy` each, as Terraform sizes them;
- `heavy` + 1 stay free always: for a nightly run, which Cloud Scheduler starts at its hour whatever
  runs, and for the dispatcher's own 1 vCPU.
What does not fit waits in the queue. A gate suite that waits holds new heavy stages back, so it gets
the room as they end; smaller jobs still start where they fit. Without the setting nothing is counted,
as before.
"""
from dataclasses import dataclass

DISPATCHER_VCPU = 1   # terraform/jobs.tf, dispatch_size
DEFAULT_SIZES = {"heavy": 8, "light": 2}   # terraform/variables.tf: heavy_cpu and light_cpu's defaults


def budget_of(config) -> dict | None:
    """What the dispatcher and the laptop count against: `max`, what stays free, and what each kind of job
    needs. None without the `vcpu` setting."""
    if not config.vcpu:
        return None
    heavy, light = config.vcpu["heavy"], config.vcpu["light"]
    suite = (config.gate_suite["shards"] + 1) * heavy if config.gate_suite else 0
    return {"max": config.vcpu["max"], "kept_free": heavy + DISPATCHER_VCPU,
            "needs": {"heavy": heavy, "light": light, "coordinate": light, "suite": suite}}


def in_use(budget: dict, running: dict) -> int:
    """The vCPU in use: what stays free, plus each running job at its size. `running` counts jobs by kind."""
    return budget["kept_free"] + sum(budget["needs"][kind] * count for kind, count in running.items())


@dataclass
class Room:
    """The budget during one dispatcher pass: the vCPU in use, and whether a gate suite waits for room."""
    budget: dict
    used: int
    suite_waiting: bool = False

    def fits(self, kind: str) -> bool:
        return self.used + self.budget["needs"][kind] <= self.budget["max"]

    def take(self, kind: str) -> None:
        self.used += self.budget["needs"][kind]
