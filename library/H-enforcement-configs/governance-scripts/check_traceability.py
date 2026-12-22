#!/usr/bin/env python3
"""Traceability checker for governed SDD (v2.7.0).

Copy to governance/scripts/check_traceability.py.
Finds requirement IDs in spec.md and checks they appear in tasks.md and (from the
implement stage on) in tests. Two ID styles are accepted, and may be mixed:
  plain          FR-012, NFR-007, AC-031
  area-qualified FS-CAP-01, FS-R2-14, NFR-SEC-A09, SIM-M365-01   (prefix-AREA-number; the area may hold digits after its
                 first letter; the number may carry one leading letter)
Prefixes: FR and FS (functional), NFR, AC. Add your own (for example SIM, SYN, BRU) one per line in
governance/trace-prefixes.txt; lines starting with # are ignored.

  check_traceability.py --feature 001 --stage tasks
  check_traceability.py --feature 001 --stage implement --report specs/001-x/traceability.md
  check_traceability.py --feature 001 --stage implement --tests apps services tests

Tests are looked for in every source folder by default, because unit tests sit beside the code they test.
"""
import argparse, glob, os, re, sys

PREFIX_FILE = os.path.join("governance", "trace-prefixes.txt")
PREFIXES = ["FR", "FS", "NFR", "AC"]
if os.path.exists(PREFIX_FILE):
    for _l in open(PREFIX_FILE):
        _l = _l.strip().upper()
        if _l and not _l.startswith("#") and re.fullmatch(r"[A-Z]{2,6}", _l) and _l not in PREFIXES:
            PREFIXES.append(_l)
_P = "|".join(sorted(PREFIXES, key=len, reverse=True))
ID = re.compile(r"\b((?:%s)(?:-[A-Z][A-Z0-9]{1,5})?-[A-Z]?\d{2,4})\b" % _P)
LOOSE = re.compile(r"(?<![A-Za-z0-9])(%s)(?:[_-]([a-z][a-z0-9]{1,5}))?[_-]([a-z]?\d{2,4})(?!\d)" % _P.lower(), re.I)
TASK = re.compile(r"^\s*-\s*\[[ xX]\]\s*(T\d{3,4})\b(.*)$")
TEST_EXT = (".py", ".ts", ".tsx", ".js", ".jsx", ".cs", ".java", ".go", ".rb", ".kt", ".feature", ".spec")


def norm(i):
    """FR-12 -> FR-012; FS-CAP-1 -> FS-CAP-01 (area-qualified IDs keep two digits)."""
    parts = i.upper().split("-")
    m = re.fullmatch(r"([A-Z]?)(\d+)", parts[-1])
    letter, num = m.group(1), int(m.group(2))
    if len(parts) == 3 or letter:
        return "-".join(parts[:-1]) + f"-{letter}{num:02d}"
    return f"{parts[0]}-{num:03d}"


# Where tests may sit. Unit tests live beside the code, so every source folder is searched.
TEST_FOLDERS = ["tests", "apps", "services", "connectors", "packages", "mocks", "scenarios"]
TEST_NAME = re.compile(r"(\.test\.|\.spec\.|_test\.|^test_|/tests?/|/__tests__/|\.feature$)")


def test_ids(test_dirs):
    """Return {requirement ID: files that name it}, looking only at test files."""
    found = {}
    paths = [p for d in test_dirs for p in glob.glob(os.path.join(d, "**", "*"), recursive=True)]
    for path in paths:
        if not os.path.isfile(path) or not path.endswith(TEST_EXT) or "node_modules" in path:
            continue
        if not TEST_NAME.search(path.replace(os.sep, "/")) and not os.path.basename(path).startswith("test_"):
            continue
        text = open(path, errors="ignore").read()
        for m in ID.findall(text):
            found.setdefault(norm(m), set()).add(path)
        for pfx, area, n in LOOSE.findall(text):  # test_fs_cap_01, test_fr012, nfr-sec-03
            raw = f"{pfx}-{area}-{n}" if area else f"{pfx}-{n}"
            found.setdefault(norm(raw), set()).add(path)
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feature", required=True)
    ap.add_argument("--stage", choices=["tasks", "implement", "converge"], default="tasks")
    ap.add_argument("--tests", nargs="+", default=[d for d in TEST_FOLDERS if os.path.isdir(d)] or ["tests"],
                    help="folders to search for tests (default: every source folder that exists)")
    ap.add_argument("--report")
    ap.add_argument("--include-ac", action="store_true", help="also require AC IDs in tasks")
    a = ap.parse_args()

    # Accept Spec Kit's number ("002"), the folder name, or a backlog id such as "F-002".
    backlog_id = re.fullmatch(r"[A-Za-z]+-?(\d+)", a.feature)
    wanted = f"{int(backlog_id.group(1)):03d}" if backlog_id else a.feature
    folders = sorted(glob.glob(os.path.join("specs", f"{wanted}*")))
    if not folders:
        sys.exit(f"No specs folder for feature {a.feature}")
    fd = folders[0]
    spec, tasks = os.path.join(fd, "spec.md"), os.path.join(fd, "tasks.md")
    if not os.path.exists(spec):
        sys.exit(f"Missing {spec}")
    req = {norm(i) for i in ID.findall(open(spec).read())}
    if not a.include_ac:
        req = {i for i in req if not i.startswith("AC-")}

    task_map, untraced = {}, []
    if os.path.exists(tasks):
        for line in open(tasks):
            m = TASK.match(line)
            if not m:
                continue
            ids = {norm(i) for i in ID.findall(m.group(2))}
            if not ids:
                untraced.append(m.group(1))
            for i in ids:
                task_map.setdefault(i, []).append(m.group(1))
    else:
        untraced.append("(tasks.md missing)")

    no_task = sorted(i for i in req if i not in task_map)
    orphan = sorted(i for i in task_map if i not in req and not i.startswith("AC-"))
    no_test = []
    tmap = {}
    if a.stage in ("implement", "converge"):
        tmap = test_ids(a.tests)
        no_test = sorted(i for i in req if i not in tmap)

    lines = [f"# Traceability — {os.path.basename(fd)} (stage: {a.stage})", "",
             "| ID | Tasks | Tests |", "|---|---|---|"]
    for i in sorted(req):
        lines.append(f"| {i} | {', '.join(task_map.get(i, [])) or '—'} | "
                     f"{len(tmap.get(i, [])) if a.stage != 'tasks' else 'n/a'} |")
    lines += ["", f"Requirements without tasks: {', '.join(no_task) or 'none'}",
              f"Tasks without trace IDs: {', '.join(untraced) or 'none'}",
              f"IDs in tasks not in spec: {', '.join(orphan) or 'none'}"]
    if a.stage != "tasks":
        lines.append(f"Requirements without tests: {', '.join(no_test) or 'none'}")
    out = "\n".join(lines) + "\n"
    print(out)
    if a.report:
        open(a.report, "w").write(out)
    failed = bool(no_task or untraced or orphan or no_test)
    print("TRACEABILITY " + ("FAILED" if failed else "PASSED"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
