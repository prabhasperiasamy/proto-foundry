"""Cloud Run in memory, for the dispatcher and status tests (tasks T037, T042).

`run` starts an execution that is listed as running until the test ends it with `end`, and records
the job and the environment overrides it was given. Execution names are full resource names, as
Cloud Run returns them; leases hold the short name after the last slash.
"""
PARENT = "projects/sdd-test/locations/australia-southeast1"


class FakeJobRunner:
    def __init__(self, running: dict | None = None):
        """`running` maps a job to how many of its executions are already running."""
        self.listed = {}
        self.runs = []
        self.cancelled = []
        for job, count in (running or {}).items():
            for _ in range(count):
                self.add(job, "running")

    def add(self, job: str, state: str, short: str | None = None) -> str:
        """List one more execution of `job` in `state`; return its short name."""
        short = short or f"{job}-e{sum(len(items) for items in self.listed.values()) + 1:03d}"
        self.listed.setdefault(job, []).append({"name": f"{PARENT}/jobs/{job}/executions/{short}", "state": state})
        return short

    def end(self, short: str, state: str = "succeeded") -> None:
        for items in self.listed.values():
            for item in items:
                if item["name"].endswith(f"/{short}"):
                    item["state"] = state

    def run(self, job: str, overrides: dict) -> str:
        short = self.add(job, "running")
        self.runs.append({"job": job, "overrides": dict(overrides), "execution": short})
        return f"{PARENT}/jobs/{job}/executions/{short}"

    def executions(self, job: str) -> list[dict]:
        return [dict(item) for item in self.listed.get(job, [])]

    def cancel(self, execution: str) -> None:
        self.cancelled.append(execution)
