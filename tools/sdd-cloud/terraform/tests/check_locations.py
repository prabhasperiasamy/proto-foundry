"""After an apply: list every created resource's location and fail on anything outside Australia.

Spec NFR-05 keeps every resource in an Australian region. terraform test checks the configuration
with a mock provider; this checks what Google actually created. The owner runs it after
`terraform apply` (the builder never applies):

    terraform show -json > show.json
    python3 tests/check_locations.py show.json

Exit code 0 when every location starts with `australia-`, 1 otherwise.
"""
from __future__ import annotations

import json
import sys

AUSTRALIAN_PREFIX = "australia-"

# Resource types that are stored somewhere, so they must report a location. Service accounts, IAM
# bindings and enabled APIs have none: they are global by nature and hold no product data.
TYPES_WITH_A_LOCATION = {
    "google_artifact_registry_repository",
    "google_cloudbuild_trigger",          # a trigger with no location is global (T055)
    "google_compute_router",              # T056: the egress network's router, NAT and subnet
    "google_compute_router_nat",
    "google_compute_subnetwork",
    "google_cloud_run_v2_job",
    "google_cloud_scheduler_job",
    "google_logging_project_bucket_config",
    "google_secret_manager_secret",
    "google_storage_bucket",
}

# The attribute names that hold a location in the Google provider's resources.
LOCATION_KEYS = ("location", "region")


def locations_in(values) -> list[str]:
    """Every location or region value anywhere in a resource's attributes (nested blocks included,
    for example the replicas of a secret)."""
    found = []
    if isinstance(values, dict):
        for key, value in values.items():
            if key in LOCATION_KEYS and isinstance(value, str) and value:
                found.append(value)
            else:
                found += locations_in(value)
    elif isinstance(values, list):
        for item in values:
            found += locations_in(item)
    return found


def managed_resources(module: dict) -> list[dict]:
    """The managed resources of a module and of its child modules."""
    resources = [r for r in module.get("resources", []) if r.get("mode") == "managed"]
    for child in module.get("child_modules", []):
        resources += managed_resources(child)
    return resources


def check(show: dict) -> tuple[list[str], list[str]]:
    """Return (report lines, problems) for the state in `terraform show -json` output."""
    report, problems = [], []
    for resource in managed_resources(show.get("values", {}).get("root_module", {})):
        address = resource["address"]
        locations = locations_in(resource.get("values", {}))
        if not locations:
            if resource["type"] in TYPES_WITH_A_LOCATION:
                problems.append(f"{address} has no location (it may be stored outside Australia)")
            report.append(f"{address}: no location (global by nature)")
            continue
        report.append(f"{address}: {', '.join(locations)}")
        for location in locations:
            if not location.lower().startswith(AUSTRALIAN_PREFIX):
                problems.append(f"{address} is in {location} (outside Australia)")
    return report, problems


def main(path: str) -> int:
    with open(path) as file:
        report, problems = check(json.load(file))
    print("\n".join(report))
    if problems:
        print("\nOUTSIDE AUSTRALIA OR UNKNOWN:")
        print("\n".join(f"- {problem}" for problem in problems))
        return 1
    print("\nEvery location is in Australia.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
