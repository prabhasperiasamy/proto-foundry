#!/usr/bin/env python3
"""Re-approve the constitution after a change made outside the constitution gate, in the same commit.

  python3 tools/sdd_amend_constitution.py --by <github login> --name "Full Name" --notes "what changed and why"

The project's G1 record binds the constitution by its SHA-256, and every gate check chains through G1. A
constitution edited by hand (a delegation article, a wording fix) without a new G1 record stops every feature
at its next gate with "G1 STALE" until the record follows. In the first product the record followed 18 hours
later (docs/lessons.md, lesson 1). This tool writes the record the driver would write, for the person named,
and prints the one commit that carries the constitution and the record together. It never commits.

Run it in the product's main checkout. A person runs it: the hooks refuse an agent's write to
governance/approvals/, and an approval is a person's decision. Standard library plus the driver's own module.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sdd_governed  # noqa: E402  (the driver's record writer, so the record is byte-for-byte the driver's)

G1 = "governance/approvals/project/G1.yaml"


class Nothing(Exception):
    """Nothing to record: the G1 record already binds the constitution as it is."""


def recorded_hash(record_text: str) -> str | None:
    for line in record_text.splitlines():
        line = line.strip()
        if line.startswith("sha256:"):
            return line.split(":", 1)[1].strip().strip('"')
    return None


def amend(repo: Path, by: str, name: str | None, notes: str) -> str:
    """Write the G1 record for the constitution as it stands and return the person's next command."""
    repo = Path(repo).resolve()
    constitution = repo / sdd_governed.CONSTITUTION
    record = repo / G1
    if not constitution.is_file():
        raise sdd_governed.Problem(f"no constitution at {constitution}; run the constitution stage first (sdd run C-0)")
    if not record.is_file():
        raise sdd_governed.Problem(f"no G1 record at {record}: the first approval is the constitution gate's, "
                                   "not this tool's (sdd approve C-0 constitution)")
    before = recorded_hash(record.read_text())
    now = sdd_governed.sha256(constitution)
    if before == now:
        raise Nothing(f"G1 already binds this constitution ({now[:12]}); nothing to record")
    login, full = sdd_governed.approver(by, name, repo)
    written = sdd_governed.write_record(repo, "G1", None, login, full, None, notes)
    return "\n".join([
        f"G1 re-approved by {full} ({login}): {sdd_governed.CONSTITUTION} {before[:12] if before else '?'} -> {now[:12]}",
        f"record: {written.relative_to(repo).as_posix()}",
        "",
        "Commit both together, so no gate check ever sees one without the other:",
        f"  git -C {repo} add {sdd_governed.CONSTITUTION} {G1} && "
        f"git -C {repo} commit -m \"constitution: {notes}\"",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--by", help="your GitHub login (or SDD_APPROVER_GITHUB)")
    parser.add_argument("--name", help="your full name (or SDD_APPROVER_NAME, or git user.name)")
    parser.add_argument("--notes", required=True, help="what changed and why; goes into the record and the commit")
    parser.add_argument("--repo", default=".", help="the product's main checkout (default: here)")
    args = parser.parse_args(argv)
    try:
        print(amend(Path(args.repo), args.by, args.name, args.notes))
    except Nothing as nothing:
        print(nothing)
        return 0
    except sdd_governed.Problem as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
