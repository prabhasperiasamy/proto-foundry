#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.4"]
# ///
"""sdd-engine: install the SDD engine into a product repository at a pinned version, and keep it there.

    tools/sdd_engine.py install --from <engine checkout> --into <product>
    tools/sdd_engine.py check   [--in <product>] [--from <engine checkout>]
    tools/sdd_engine.py diff    --from <engine checkout> [--in <product>]
    tools/sdd_engine.py upgrade --from <engine checkout> [--in <product>] [--even-while-held]

The engine checkout is this repository at the version to install (a tag checked out). engine-manifest.yaml
there says which files are the engine's (verbatim), which are copied once and then the product's (seeded),
and which are never the engine's (product). The product keeps every file at the same path it has in the
engine, so nothing that reads those paths changes (the proposal, tools/sdd-cloud/docs/proposals/
engine-repository.md, section 3).

The install writes .sdd-engine.lock in the product: the engine version and commit, and the SHA-256 of
every verbatim file as copied. From then on:
  - check   compares the product's files with the lock; a changed or missing engine file is drift;
  - diff    shows what an upgrade to another checkout would add, replace, leave or no longer carry;
  - upgrade replaces engine files the product has not changed since the lock, adds new ones, and stops
            without writing anything if a product changed an engine file by hand (port the change into
            the engine, or record it under local_patches in the lock, and upgrade then leaves it alone).

Run by a person: every target path is human-owned in a product, and the result is a commit of theirs.
It never runs git in the product, never deletes a product file, never touches .sdd/ run state.
Like tools/sdd.py this is a uv script: uv installs PyYAML on first use.
"""
import argparse
import hashlib
import os
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

MANIFEST = "engine-manifest.yaml"
LOCK = ".sdd-engine.lock"
VERSION_FILE = "VERSION"
LEASE_COPIES = ".sdd/cloud/leases"        # sdd-cloud keeps a copy of each lease it holds here (layout.py)
SKIP_FOLDERS = {".git", "__pycache__", ".terraform", "node_modules"}
SKIP_SUFFIXES = (".tfvars", ".tfstate", ".tfstate.backup")


class EngineRefusal(Exception):
    """The command will not run as asked; nothing was written."""


class ManifestError(Exception):
    """engine-manifest.yaml names something the engine checkout does not have."""


@dataclass
class Report:
    """What a command did or would do. Every list holds repository-relative paths, sorted."""
    kind: str
    version: str = ""
    commit: str = ""
    from_version: str = ""
    to_version: str = ""
    ok: bool = True
    copied: list = field(default_factory=list)
    identical: list = field(default_factory=list)
    seeded: list = field(default_factory=list)
    seeded_kept: list = field(default_factory=list)
    skipped_adapted: list = field(default_factory=list)
    unchanged: list = field(default_factory=list)
    changed: list = field(default_factory=list)
    missing: list = field(default_factory=list)
    patched: list = field(default_factory=list)
    newer_seeded: list = field(default_factory=list)
    add: list = field(default_factory=list)
    replace: list = field(default_factory=list)
    gone: list = field(default_factory=list)
    replaced: list = field(default_factory=list)
    added: list = field(default_factory=list)
    skipped_patched: list = field(default_factory=list)

    def text(self) -> str:
        lines = []
        if self.kind == "install":
            lines.append(f"installed engine {self.version} ({self.commit[:12]}): copied {len(self.copied)}, "
                         f"identical {len(self.identical)}, seeded {len(self.seeded)}, seeded kept "
                         f"{len(self.seeded_kept)}, skipped {len(self.skipped_adapted)} adapted")
            lines += [f"  skipped adapted (decision pending): {p}" for p in self.skipped_adapted]
        elif self.kind == "check":
            lines.append(f"engine {self.version} ({self.commit[:12]}): {len(self.unchanged)} files unchanged, "
                         f"{len(self.patched)} patched locally")
            lines += [f"  changed: {p}" for p in self.changed]
            lines += [f"  missing: {p}" for p in self.missing]
            lines += [f"  newer template for seeded file: {p}" for p in self.newer_seeded]
            lines.append("ok" if self.ok else "drift: an engine file changed or is missing; "
                         "upgrade from a checkout, or record the change under local_patches")
        elif self.kind == "diff":
            lines.append(f"{self.from_version} -> {self.to_version}: add {len(self.add)}, replace "
                         f"{len(self.replace)}, unchanged {len(self.unchanged)}, no longer in the engine {len(self.gone)}")
            lines += [f"  add: {p}" for p in self.add]
            lines += [f"  replace: {p}" for p in self.replace]
            lines += [f"  no longer in the engine (kept): {p}" for p in self.gone]
        elif self.kind == "upgrade":
            lines.append(f"upgraded {self.from_version} -> {self.to_version} ({self.commit[:12]}): replaced "
                         f"{len(self.replaced)}, added {len(self.added)}, unchanged {len(self.unchanged)}, "
                         f"seeded {len(self.seeded)}, skipped {len(self.skipped_patched)} patched, "
                         f"no longer in the engine {len(self.gone)} (kept)")
            lines += [f"  replaced: {p}" for p in self.replaced]
            lines += [f"  added: {p}" for p in self.added]
            lines += [f"  skipped (local patch): {p}" for p in self.skipped_patched]
            lines += [f"  no longer in the engine (kept): {p}" for p in self.gone]
        return "\n".join(lines)


# --- reading the engine --------------------------------------------------------------------------------------------

def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_manifest(engine: Path) -> dict:
    path = Path(engine) / MANIFEST
    if not path.is_file():
        raise ManifestError(f"no {MANIFEST} in {engine}")
    return yaml.safe_load(path.read_text())


def engine_files(engine: Path) -> list[str]:
    """Every file the engine checkout carries. In a git checkout that is the tracked files, so a working
    copy's untracked files (a .tfvars, a scratch file) are never installed."""
    engine = Path(engine)
    if (engine / ".git").exists():
        out = subprocess.run(["git", "ls-files", "-z"], cwd=engine, check=True, capture_output=True).stdout
        return sorted(p.decode() for p in out.split(b"\0") if p)
    files = []
    for folder, subfolders, names in os.walk(engine):
        subfolders[:] = [s for s in subfolders if s not in SKIP_FOLDERS]
        for name in names:
            if not name.endswith(SKIP_SUFFIXES):
                files.append(os.path.relpath(os.path.join(folder, name), engine).replace(os.sep, "/"))
    return sorted(files)


def expand(patterns: list, files: list[str]) -> list[str]:
    """Resolve the manifest's paths against the engine's files. A pattern ending in /** is every file under
    that folder; anything else must be one of the engine's files."""
    found, missing = [], []
    for pattern in patterns:
        if pattern.endswith("/**"):
            prefix = pattern[:-2]
            found += [f for f in files if f.startswith(prefix)]
        elif pattern in files:
            found.append(pattern)
        else:
            missing.append(pattern)
    if missing:
        raise ManifestError("the manifest names files the engine checkout does not have: " + ", ".join(missing))
    return sorted(set(found))


def verbatim_paths(manifest: dict, engine: Path) -> list[str]:
    patterns = list(manifest["engine_code"].get("verbatim", [])) + list(manifest.get("library_files", {}).get("verbatim", []))
    return expand(patterns, engine_files(engine))


def seeded_paths(manifest: dict) -> list[str]:
    """Seeded files come from engine_code and from library_files alike: copied once, then the product's."""
    return sorted(list(manifest["engine_code"].get("seeded", []))
                  + list(manifest.get("library_files", {}).get("seeded", [])))


def adapted_paths(manifest: dict) -> list[str]:
    return sorted(manifest.get("library_files", {}).get("adapted_decision_pending", []))


def engine_version(engine: Path) -> tuple[str, str]:
    """The VERSION file and the checkout's commit ("none" outside git)."""
    path = Path(engine) / VERSION_FILE
    if not path.is_file():
        raise ManifestError(f"no {VERSION_FILE} in {engine}")
    commit = "none"
    if (Path(engine) / ".git").exists():
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=engine, check=True,
                                capture_output=True, text=True).stdout.strip()
    return path.read_text().strip(), commit


# --- the lock -------------------------------------------------------------------------------------------------------

def read_lock(product: Path, for_command: str) -> dict:
    path = Path(product) / LOCK
    if not path.is_file():
        raise EngineRefusal(f"{product} has no {LOCK}: run sdd-engine install first, then {for_command}")
    return yaml.safe_load(path.read_text())


def write_lock(product: Path, lock: dict) -> None:
    (Path(product) / LOCK).write_text(yaml.safe_dump(lock, sort_keys=False))


def patched_paths(lock: dict) -> set:
    return {entry["path"] for entry in lock.get("local_patches", [])}


def copy_in(engine: Path, product: Path, rel: str) -> None:
    target = Path(product) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((Path(engine) / rel).read_bytes())


# --- the commands ---------------------------------------------------------------------------------------------------

def install(engine, product) -> Report:
    engine, product = Path(engine), Path(product)
    if (product / LOCK).exists():
        raise EngineRefusal(f"{product} already has {LOCK}: use sdd-engine upgrade")
    manifest = read_manifest(engine)
    verbatim, seeded, adapted = verbatim_paths(manifest, engine), seeded_paths(manifest), adapted_paths(manifest)
    expand(seeded, engine_files(engine))             # a seeded file must exist in the engine too
    version, commit = engine_version(engine)
    # A product file that differs from the engine's is a hand copy with its own edits. Installing over it
    # would lose them silently, so nothing is written until a person has looked.
    conflicts = [p for p in verbatim if (product / p).exists() and sha256_of(product / p) != sha256_of(engine / p)]
    if conflicts:
        raise EngineRefusal("these files exist in the product and differ from the engine's; compare them, then "
                            "remove or replace them before installing: " + ", ".join(conflicts))
    report = Report("install", version=version, commit=commit, skipped_adapted=adapted)
    files = {}
    for rel in verbatim:
        if (product / rel).exists():
            report.identical.append(rel)
        else:
            copy_in(engine, product, rel)
            report.copied.append(rel)
        files[rel] = sha256_of(engine / rel)
    seeded_record = {}
    for rel in seeded:
        if (product / rel).exists():
            report.seeded_kept.append(rel)
        else:
            copy_in(engine, product, rel)
            report.seeded.append(rel)
            seeded_record[rel] = sha256_of(engine / rel)
    write_lock(product, {"engine": str(engine), "version": version, "commit": commit,
                         "installed": date.today().isoformat(), "files": files, "seeded": seeded_record,
                         "local_patches": []})
    return report


def check(product, engine=None) -> Report:
    product = Path(product)
    lock = read_lock(product, "check")
    report = Report("check", version=lock["version"], commit=lock["commit"])
    patched = patched_paths(lock)
    for rel, digest in lock["files"].items():
        if rel in patched:
            report.patched.append(rel)
        elif not (product / rel).is_file():
            report.missing.append(rel)
        elif sha256_of(product / rel) != digest:
            report.changed.append(rel)
        else:
            report.unchanged.append(rel)
    if engine is not None:
        # A newer template is information for the product's owner, never a reason to fail or to overwrite.
        for rel, digest in lock.get("seeded", {}).items():
            source = Path(engine) / rel
            if source.is_file() and sha256_of(source) != digest:
                report.newer_seeded.append(rel)
    report.ok = not report.changed and not report.missing
    return report


def diff(engine, product) -> Report:
    engine, product = Path(engine), Path(product)
    lock = read_lock(product, "diff")
    manifest = read_manifest(engine)
    verbatim = verbatim_paths(manifest, engine)
    to_version, _ = engine_version(engine)
    report = Report("diff", from_version=lock["version"], to_version=to_version)
    for rel in verbatim:
        if rel not in lock["files"]:
            report.add.append(rel)
        elif not (product / rel).is_file() or sha256_of(product / rel) != sha256_of(engine / rel):
            report.replace.append(rel)
        else:
            report.unchanged.append(rel)
    report.gone = sorted(set(lock["files"]) - set(verbatim))
    return report


def upgrade(engine, product, even_while_held: bool = False) -> Report:
    engine, product = Path(engine), Path(product)
    lock = read_lock(product, "upgrade")
    held = sorted(p.stem for p in (product / LEASE_COPIES).glob("*.json"))
    if held and not even_while_held:
        # A feature the cloud holds runs the driver from its own restored commit, but its pull and the next
        # send use the laptop's copy; changing that copy under a run is the owner's call, not the default.
        raise EngineRefusal("the cloud holds " + ", ".join(held) + ": wait for them, or pass --even-while-held")
    patched = patched_paths(lock)
    locally_changed = [rel for rel, digest in lock["files"].items()
                       if rel not in patched and (product / rel).is_file() and sha256_of(product / rel) != digest]
    if locally_changed:
        raise EngineRefusal("these engine files were changed in the product since the lock; port the change into "
                            "the engine, or record each under local_patches in " + LOCK + ", then upgrade: "
                            + ", ".join(locally_changed))
    manifest = read_manifest(engine)
    verbatim, seeded = verbatim_paths(manifest, engine), seeded_paths(manifest)
    expand(seeded, engine_files(engine))
    to_version, commit = engine_version(engine)
    report = Report("upgrade", from_version=lock["version"], to_version=to_version, commit=commit)
    files = {}
    for rel in verbatim:
        files[rel] = sha256_of(engine / rel)          # the engine's hash, so check knows a patched file is patched
        if rel in patched:
            report.skipped_patched.append(rel)
        elif not (product / rel).is_file():
            copy_in(engine, product, rel)
            report.added.append(rel)
        elif sha256_of(product / rel) != files[rel]:
            copy_in(engine, product, rel)
            report.replaced.append(rel)
        else:
            report.unchanged.append(rel)
    report.gone = sorted(set(lock["files"]) - set(verbatim))   # listed, never deleted: the product decides
    seeded_record = dict(lock.get("seeded", {}))
    for rel in seeded:
        if not (product / rel).exists():
            copy_in(engine, product, rel)
            report.seeded.append(rel)
            seeded_record[rel] = sha256_of(engine / rel)
    write_lock(product, {"engine": str(engine), "version": to_version, "commit": commit,
                         "installed": date.today().isoformat(), "files": files, "seeded": seeded_record,
                         "local_patches": lock.get("local_patches", [])})
    return report


# --- the command line -----------------------------------------------------------------------------------------------

def init_module():
    """tools/sdd_init.py, next to this file: the init command lives there so that a product's copy of this
    installer (which has no init to run) stays small. Imported by path, so `uv run tools/sdd_engine.py`
    finds it from any working folder."""
    here = Path(__file__).resolve().parent
    if not (here / "sdd_init.py").is_file():
        return None   # a product's installed copy: install, check, diff and upgrade only
    sys.path.insert(0, str(here))
    import sdd_init
    return sdd_init


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="sdd-engine", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("install", help="copy the engine into a product that has none, and write the lock")
    p.add_argument("--from", dest="engine", required=True, help="the engine checkout at the version to install")
    p.add_argument("--into", dest="product", required=True, help="the product repository")
    p = commands.add_parser("check", help="compare the product's engine files with the lock")
    p.add_argument("--in", dest="product", default=".", help="the product repository (default: here)")
    p.add_argument("--from", dest="engine", default=None, help="an engine checkout, to report newer templates")
    p = commands.add_parser("diff", help="what an upgrade to this checkout would change")
    p.add_argument("--from", dest="engine", required=True)
    p.add_argument("--in", dest="product", default=".")
    p = commands.add_parser("upgrade", help="replace the engine files the product has not changed, and move the lock")
    p.add_argument("--from", dest="engine", required=True)
    p.add_argument("--in", dest="product", default=".")
    p.add_argument("--even-while-held", action="store_true", help="upgrade although the cloud holds a feature")
    sdd_init = init_module()
    if sdd_init:
        sdd_init.add_arguments(commands.add_parser("init", help="a new product from the engine: its settings, the "
                                                                "engine, the library documents, the delegation record"))
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            options = sdd_init.options_from(args)
            print(sdd_init.init(args.engine, args.product, options, install, read_manifest).text(options))
            return 0
        if args.command == "install":
            report = install(args.engine, args.product)
        elif args.command == "check":
            report = check(args.product, args.engine)
        elif args.command == "diff":
            report = diff(args.engine, args.product)
        else:
            report = upgrade(args.engine, args.product, even_while_held=args.even_while_held)
    except (EngineRefusal, ManifestError) + ((sdd_init.InitRefusal,) if sdd_init else ()) as refusal:
        print(f"sdd-engine: {refusal}", file=sys.stderr)
        return 2
    print(report.text())
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
