#!/usr/bin/env python3
"""Check that data and processing stay in Australia (gate GTE-RES-01; NFR-ARC-02, NFR-AI-01).

  python3 governance/scripts/check_residency.py            # fail on a region outside Australia
  python3 governance/scripts/check_residency.py --strict   # also fail on unrecorded locations

Three checks:
  1. Infrastructure code names no Azure region outside Australia, in any form
     ('eastus', "East US", a parameter file, a pipeline step).
  2. Infrastructure code uses no AI deployment type that processes data across regions.
  3. Integration catalogue: every system in live scope has its processing location filled in.
     Unfilled entries are warnings; with --strict they fail.

Needs PyYAML. Run from the repo root. Reads files only; changes nothing.

Limits: a region passed in at deploy time cannot be seen here. Azure Policy (allowed
locations) on the subscription is the control that covers that case.
"""
import argparse
import os
import re
import sys

import yaml

CATALOGUE = "governance/semantics/integration-catalogue.yaml"

INFRA_FOLDERS = ["infra", "deploy", "pipeline", "environments"]
INFRA_SUFFIXES = (".bicep", ".bicepparam", ".tf", ".tfvars", ".json", ".yml", ".yaml", ".sh", ".ps1")
INFRA_ANYWHERE = (".bicep", ".bicepparam", ".tf", ".tfvars", ".parameters.json")   # checked wherever they sit
SKIP_FOLDERS = {".git", "node_modules", "dist", "build", ".tools", "governance", "specs", "docs"}

# Azure regions outside Australia. .claude/hooks/guard_content.py holds the same list;
# test_hooks.py fails if the two differ.
NON_AUSTRALIAN_REGIONS = [
    "eastus", "eastus2", "eastus3", "westus", "westus2", "westus3", "centralus", "northcentralus", "southcentralus",
    "westcentralus", "canadacentral", "canadaeast", "brazilsouth", "brazilsoutheast", "mexicocentral", "chilecentral",
    "northeurope", "westeurope", "uksouth", "ukwest", "francecentral", "francesouth", "germanywestcentral",
    "germanynorth", "switzerlandnorth", "switzerlandwest", "norwayeast", "norwaywest", "swedencentral", "swedensouth",
    "polandcentral", "italynorth", "spaincentral", "austriaeast", "belgiumcentral", "denmarkeast", "finlandcentral",
    "greececentral", "uaenorth", "uaecentral", "qatarcentral", "israelcentral", "saudiarabiaeast",
    "southafricanorth", "southafricawest", "centralindia", "southindia", "westindia", "jioindiawest", "jioindiacentral",
    "eastasia", "southeastasia", "japaneast", "japanwest", "koreacentral", "koreasouth", "indonesiacentral",
    "malaysiawest", "newzealandnorth", "taiwannorth",
]
# Matches "eastus" and "East US", but not a longer word that merely contains one.
_region_words = "|".join(re.sub(r"(?<=[a-z])(?=us\d?$|asia$|europe$|india$|africa$|central$|north$|south$|east$|west$)", r"\\s?", name)
                         for name in sorted(NON_AUSTRALIAN_REGIONS, key=len, reverse=True))
REGION = re.compile(r"(?<![A-Za-z0-9])(" + _region_words + r")(?![A-Za-z0-9])", re.IGNORECASE)
CROSS_REGION_DEPLOYMENT = re.compile(r"\b(GlobalStandard|GlobalBatch|GlobalProvisionedManaged|DataZoneStandard|DataZoneBatch|DataZoneProvisionedManaged)\b")


def infra_files():
    """Yield every infrastructure file: everything under the infra folders, and infra file types anywhere."""
    seen = set()
    for directory, subfolders, names in os.walk("."):
        subfolders[:] = [name for name in subfolders if name not in SKIP_FOLDERS]
        top = os.path.relpath(directory, ".").split(os.sep)[0]
        for name in names:
            path = os.path.relpath(os.path.join(directory, name), ".")
            in_infra_folder = top in INFRA_FOLDERS and name.endswith(INFRA_SUFFIXES)
            if (in_infra_folder or name.endswith(INFRA_ANYWHERE)) and path not in seen:
                seen.add(path)
                yield path


def code_problems():
    """Return one message per region or deployment type that takes data outside Australia."""
    problems = []
    for path in infra_files():
        with open(path, errors="ignore") as handle:
            for line_number, line in enumerate(handle, 1):
                for region in REGION.findall(line):
                    problems.append(f"{path}:{line_number}: region '{region}' is outside Australia")
                for deployment in CROSS_REGION_DEPLOYMENT.findall(line):
                    problems.append(f"{path}:{line_number}: deployment type '{deployment}' can process data outside Australia")
    return problems


def catalogue_gaps():
    """Return one message per system in live scope whose processing location is not filled in."""
    if not os.path.exists(CATALOGUE):
        return [f"{CATALOGUE} not found"]
    with open(CATALOGUE) as handle:
        catalogue = yaml.safe_load(handle)
    gaps = []
    for system in catalogue.get("systems", []):
        if system.get("status") != "baseline":
            continue   # not yet approved for live use, so no real data reaches it
        residency = str(system.get("residency", "")).strip()
        if not residency or "<" in residency:
            gaps.append(f"{system.get('id')} {system.get('name')}: processing location not recorded")
    return gaps


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strict", action="store_true", help="fail when a processing location is not recorded")
    args = parser.parse_args()

    problems = code_problems()
    gaps = catalogue_gaps()
    for problem in problems:
        print(f"FAIL  {problem}")
    for gap in gaps:
        print(f"{'FAIL' if args.strict else 'WARN'}  {gap}")

    failed = bool(problems) or (args.strict and bool(gaps))
    print(f"RESIDENCY CHECK {'FAILED' if failed else 'PASSED'}: "
          f"{len(problems)} region problem(s), {len(gaps)} unrecorded location(s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
