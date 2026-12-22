"""Check that this Python can import every module the given scripts import (spec FR-05, SC-01;
tasks T073, T074).

In a job the agent runs `python3 governance/scripts/check_residency.py` and the Claude Code hooks
with the image's system Python, not with sdd-cloud's own environment. On the laptop the same
commands run with the laptop's `python3`, which has PyYAML. A module missing here makes a check
that runs on the laptop fail in a job (phase1-evidence.md, defect 3). So the image's self-test runs
this with the agent's `python3` on the image's copy of the governance scripts and hooks.

Usage: python3 check_agent_python.py [--allow MODULE]... FOLDER...
  --allow MODULE  a module the laptop's python3 lacks too: reported as a warning, not a failure.
Exits 1 if a module is missing that is not allowed, or if a folder holds no Python scripts.
"""
import argparse
import ast
import importlib.util
import sys
from pathlib import Path


def imported_modules(script: Path) -> set:
    """The top-level names of a script's absolute imports, wherever they sit (a `try` block too:
    check_gate.py imports PyYAML inside one, and the laptop has PyYAML)."""
    names = set()
    for node in ast.walk(ast.parse(script.read_text(encoding="utf-8"), filename=str(script))):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def missing_modules(folder: Path) -> dict:
    """Each module a script in the folder imports that this Python cannot find, with the scripts
    that import it. A script in the same folder is not a module to find: the hooks import their
    sibling `protected_paths.py`, which Python finds beside the script that runs."""
    scripts = sorted(folder.glob("*.py"))
    siblings = {script.stem for script in scripts}
    missing = {}
    for script in scripts:
        for name in sorted(imported_modules(script) - siblings):
            if importlib.util.find_spec(name) is None:
                missing.setdefault(name, []).append(str(script))
    return missing


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--allow", action="append", default=[], metavar="MODULE",
                        help="a module the laptop's python3 lacks too")
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args(argv)

    failed = False
    missing = {}
    for folder in args.folders:
        if not list(folder.glob("*.py")):
            # A wrong path in the self-test must not pass by checking nothing.
            print(f"no Python scripts in {folder}")
            failed = True
        for name, scripts in missing_modules(folder).items():
            missing.setdefault(name, []).extend(scripts)

    for name, scripts in sorted(missing.items()):
        label = "WARNING allowed" if name in args.allow else "missing"
        print(f"{label}: {name} (imported by {', '.join(scripts)})")
        if name not in args.allow:
            failed = True
    for name in sorted(set(args.allow) - set(missing)):
        print(f"allowed module {name} is found now: remove the allowance")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
