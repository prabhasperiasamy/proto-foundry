#!/usr/bin/env python3
"""sdd-engine init: a new product repository from the engine, in one command.

A person runs `sdd-engine init` once per product (tools/sdd_engine.py adds the command line).
It writes everything a product needs before its first feature, in this order:

1. the product-level files the engine seeds, filled in from the engine's sample product:
   sdd-cloud.yaml (base branch, region, bucket prefix, the browser variable), features.yml,
   the code owners file with the owner's login;
2. the engine's files, by `sdd-engine install`, which records every file's hash in the lock;
3. the governance library's installed documents (the manifest's library_installed list), the
   starter folders and the seed files the library's own installer used to place;
4. the product's own files: AGENTS.md with the product's name, the constitution draft with the
   delegated-approvals article (constitution Article 2.1), and the delegation record that lets
   the gate policy approve a clean gate in a named delegate's name (ADR-ENGINE-01).

Nothing here is a secret: the project and bucket are environment variables the owner sets. The
constitution itself is written at the product's constitution stage (`sdd constitution`); the
baseline is approved by a person (G0). `init` prints those remaining steps.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

LIBRARY = "library"
TEMPLATES = Path(__file__).resolve().parent / "sdd_init_templates"
AGENTS_NEUTRAL = "library-A2-neutral.md"   # in sdd_init_templates: the library A2 template with placeholders
                                           # where the first product's text was (docs/owner-steps.md syncs the library)
CONSTITUTION_NEUTRAL = "constitution-neutral.md"   # in sdd_init_templates: Part A placeholders, Part B with
                                                   # Article 2.1 as the two-gate mode needs it
CONSTITUTION_DRAFT = "governance/packs/constitution/constitution.draft.md"
DELEGATION = "governance/decisions/agent-delegation.yaml"
PROTECTED_PATHS = ".claude/hooks/protected_paths.py"
CODEOWNERS = ".github/CODEOWNERS"
# Starter folders the library's installer created; .gitkeep so git keeps them.
FOLDERS = ["governance/baseline", "governance/approvals/project", "governance/decisions", "governance/packs",
           "governance/handoffs", "governance/stops", "governance/defects", "docs/adr", "docs/architecture", "specs"]
# (template in the library, starter file in the product): copied once, then the product's.
SEEDS = [("F-human-gates-and-approvals/F12-decision-log.md", "governance/decisions/DECISIONS.md"),
         ("D-supplementary-artifact-templates/D08-assumptions-and-open-questions.md", "governance/open-items.md"),
         ("D-supplementary-artifact-templates/D01-baseline-manifest.md", "governance/packs/baseline/BASELINE-MANIFEST.draft.md")]
# Product-owned files (manifest library_files.product) that init writes for a new product anyway, from the
# engine's sample, because nothing runs without them: Spec Kit's generated files and the hooks' shared list.
# They are the product's from then on (not in the lock); `specify` regenerates its own when upgraded.
SKELETON_SKIP = {"AGENTS.md", "governance/open-items.md", "governance/trace-prefixes.txt", PROTECTED_PATHS}
ENGINE_ONLY_IN_PROTECTED = ("# The engine repository:", '"LICENSE", "VERSION", "library/00-governance/**"')
TRACE_PREFIXES = ("governance/trace-prefixes.txt",
                  "# Extra requirement-ID prefixes for check_traceability.py, one per line.\n"
                  "# FR, FS, NFR and AC are built in. Add the prefixes this product's baseline uses.\n")

# Constitution Article 2, rule 1, as the two-gate mode needs it: the one exception to "people decide". The
# library's own template (J-agentic-harness) still reads as ARTICLE_2_1_ORIGINAL until the owner syncs it from
# sdd_init_templates/constitution-neutral.md (docs/owner-steps.md).
ARTICLE_2_1_ORIGINAL = ("1. Agents draft, build and report. **People decide.** Agents never approve, merge, release "
                        "or change approval records.")
ARTICLE_2_1_DELEGATED = (
    "1. Agents draft, build and report. **People decide.** Agents never approve, merge, release or change "
    "approval records, with one exception. Under a delegation record the product owner signed "
    "(`governance/decisions/agent-delegation.yaml`), fixed rules in code may approve the gates that the gate "
    "policy in `features.yml` leaves to them, in the delegate's name, when the stage's checks and its "
    "independent review are clean; and where that record allows wave approvals, the orchestrator may merge a "
    "feature into its wave branch and push `sdd/*` branches. A model never makes these decisions itself. "
    "The start gate and the pull request gate of every feature, the constitution gate, merging into the base "
    "branch or `main`, and every release stay a person's act.")


class InitRefusal(Exception):
    """Something a person must settle before init can write anything."""


@dataclass
class ProductOptions:
    name: str                      # "Fieldnotes"
    owner_github: str              # the product owner's GitHub login: code owner, approver of G0 and the gates
    owner_name: str
    delegate_github: str           # the login the gate policy approves as (an agent account the owner names)
    delegate_name: str
    expires: str                   # YYYY-MM-DD: the delegation stops counting after this day
    slug: str = ""                 # lower-case name for the bucket prefix and the browser variable
    region: str = "australia-southeast1"
    base_branch: str = "main"
    bucket_prefix: str = ""        # the product's folder in a shared bucket; default: the slug

    def __post_init__(self):
        self.slug = self.slug or slug_of(self.name)
        self.bucket_prefix = self.bucket_prefix or self.slug
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", self.slug):
            raise InitRefusal(f"slug '{self.slug}' is not a plain name: up to 40 lower-case letters, digits and dashes")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.expires) or self.expires < dt.date.today().isoformat():
            raise InitRefusal(f"expires '{self.expires}' must be a date YYYY-MM-DD that has not passed")
        for key in ("owner_github", "delegate_github"):
            value = getattr(self, key)
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", value):
                raise InitRefusal(f"{key} '{value}' is not a GitHub login")
        if self.owner_github.lower() == self.delegate_github.lower():
            raise InitRefusal("the delegate must not be the owner: the policy approves in the delegate's name, "
                              "and the owner reviews those decisions at the pr gate")


@dataclass
class InitReport:
    product: Path
    install_text: str = ""
    written: list = field(default_factory=list)      # files init wrote itself
    library: list = field(default_factory=list)      # library documents placed
    kept: list = field(default_factory=list)         # files that already existed and were left alone

    def text(self, options: ProductOptions) -> str:
        lines = [f"initialised {options.name} in {self.product}",
                 f"  {self.install_text}",
                 f"  written {len(self.written)} product files, placed {len(self.library)} library documents, "
                 f"kept {len(self.kept)} existing"]
        lines += [f"  kept: {p}" for p in self.kept]
        lines.append(NEXT_STEPS.format(name=options.name, base=options.base_branch))
        return "\n".join(lines)


NEXT_STEPS = """
Next, by hand (in this order):
  1. cd into the product, `git init -b {base}`, review the files, then `git add -A && git commit -m "{name}: engine installed"`.
  2. Fill features.yml: the project block (mission, tech stack, standards) and the first wave's features.
  3. Put the approved baseline documents in governance/baseline/, fill BASELINE-MANIFEST.md from the draft in
     governance/packs/baseline/, and record G0 (governance/templates/F11-approval-record.yaml shows the record).
  4. `uv run tools/sdd.py constitution`: the constitution stage writes .specify/memory/constitution.md from the
     project block and the draft in governance/packs/constitution/ (keep Article 2.1 as the draft has it);
     a person approves the constitution gate, which records G1.
  5. Cloud: `uv run tools/sdd-cloud/sdd-cloud.py onboard` prints the owner's commands for this product.
  6. Approve the first feature's start gate: `uv run tools/sdd.py review F-001`, then
     `uv run tools/sdd.py approve F-001 start --by <owner login>`.
"""


def slug_of(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]


def template(name: str) -> str:
    return (TEMPLATES / name).read_text()


def write_new(product: Path, rel: str, text: str, report: InitReport) -> None:
    """Write a product file only when the product lacks it: init never overwrites a person's file."""
    path = product / rel
    if path.exists():
        report.kept.append(rel)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    report.written.append(rel)


# --- the product-level files, from the engine's sample product -------------------------------------------------

def cloud_settings(sample: str, options: ProductOptions, today: str) -> str:
    """The sample product's sdd-cloud.yaml with this product's values. Line-based, so the sample's
    comments stay and a sample that changed shape is noticed here, not in a product."""
    lines = sample.splitlines()
    head_end = next(i for i, line in enumerate(lines) if line.startswith("base_branch:"))
    head = [f"# sdd-cloud settings for {options.name}, written by sdd-engine init on {today} from the engine's",
            "# sample product (tools/sdd-cloud/docs/plan.md section 3; spec FR-53). Everything repository-specific",
            "# for running SDD stages as Cloud Run jobs is here. The project ID and bucket name are the owner's",
            "# and are not in this file (spec Q3): SDD_CLOUD_PROJECT and SDD_CLOUD_BUCKET in the environment."]
    body = lines[head_end:]
    body = replace_line(body, "base_branch:", f"base_branch: {options.base_branch}")
    body = replace_line(body, "region:", f"region: {options.region}")
    body = replace_line(body, "browser_channel_env:",
                        f"browser_channel_env: {options.slug.upper().replace('-', '_')}_BROWSER_CHANNEL")
    region_at = next(i for i, line in enumerate(body) if line.startswith("region:"))
    body.insert(region_at + 1, f"bucket_prefix: {options.bucket_prefix}   # this product's folder in a bucket "
                               "shared with other products (repos/<prefix>/)")
    return "\n".join(head + body) + "\n"


def replace_line(lines: list[str], starts_with: str, new_line: str) -> list[str]:
    matches = [i for i, line in enumerate(lines) if line.startswith(starts_with)]
    if len(matches) != 1:
        raise InitRefusal(f"the engine's sample sdd-cloud.yaml has {len(matches)} lines starting with "
                          f"'{starts_with}'; one was expected")
    lines = list(lines)
    lines[matches[0]] = new_line
    return lines


def code_owners(options: ProductOptions) -> str:
    return template("codeowners.tmpl").replace("{owner_github}", options.owner_github)


def delegation_record(options: ProductOptions, today: str) -> str:
    return (template("agent-delegation.yaml.tmpl")
            .replace("{owner_name}", options.owner_name).replace("{owner_github}", options.owner_github)
            .replace("{delegate_name}", options.delegate_name).replace("{delegate_github}", options.delegate_github)
            .replace("{expires}", options.expires).replace("{date}", today).replace("{name}", options.name))


def agents_file(neutral_text: str, options: ProductOptions) -> str:
    """The neutral AGENTS template with the product's name; its other placeholders stay for the owner."""
    text = neutral_text.replace("<PRODUCT NAME>", options.name)
    # The library's copy note is for the person installing by hand; the product file does not need it.
    return re.sub(r"^> Copy to repo root as `AGENTS.md`.*\n\n", "", text, count=1, flags=re.M)


def constitution_draft(neutral_text: str, options: ProductOptions) -> str:
    """The neutral constitution template with the product's name. Article 2.1 must still read as the two-gate
    mode needs it: a template edited to drop the exception would make policy approvals unconstitutional."""
    if ARTICLE_2_1_DELEGATED not in neutral_text:
        raise InitRefusal("the constitution template no longer carries Article 2.1 as ARTICLE_2_1_DELEGATED in "
                          "tools/sdd_init.py says; align one with the other")
    return neutral_text.replace("<PRODUCT NAME>", options.name)


def product_skeleton(manifest: dict) -> list[str]:
    """The product-owned files a new product starts with, from the engine's sample."""
    return sorted(p for p in manifest.get("library_files", {}).get("product", []) if p not in SKELETON_SKIP)


def protected_paths(engine_text: str) -> str:
    """The hooks' list of human-owned paths, without the two lines that are the engine repository's own."""
    return "".join(line for line in engine_text.splitlines(keepends=True)
                   if not any(marker in line for marker in ENGINE_ONLY_IN_PROTECTED))


# --- the command ---------------------------------------------------------------------------------------------------

def init(engine, product, options: ProductOptions, install, read_manifest, today: str | None = None) -> InitReport:
    """Write the product. `install` and `read_manifest` are sdd_engine's, passed in so this module needs no
    import of the installer (the installer imports this one)."""
    engine, product = Path(engine), Path(product)
    today = today or dt.date.today().isoformat()
    library = engine / LIBRARY
    if not library.is_dir():
        raise InitRefusal(f"the engine checkout has no {LIBRARY}/ folder")
    if (product / ".sdd-engine.lock").exists():
        raise InitRefusal(f"{product} already has the engine installed (.sdd-engine.lock): use sdd-engine upgrade")
    product.mkdir(parents=True, exist_ok=True)
    report = InitReport(product=product)

    # 1. product-level files first: install() keeps a seeded file the product already has.
    write_new(product, "sdd-cloud.yaml", cloud_settings((engine / "sdd-cloud.yaml").read_text(), options, today), report)
    write_new(product, CODEOWNERS, code_owners(options), report)
    # 2. the engine's files and the lock
    report.install_text = install(engine, product).text().splitlines()[0]
    # 3. the library's installed documents, folders and seeds
    manifest = read_manifest(engine)
    for entry in manifest.get("library_files", {}).get("library_installed", []):
        source = library / entry["library"]
        if not source.is_file():
            raise InitRefusal(f"the manifest names {LIBRARY}/{entry['library']}, which the engine checkout lacks")
        target = product / entry["path"]
        if target.exists():
            report.kept.append(entry["path"])
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
            report.library.append(entry["path"])
    for rel in product_skeleton(manifest):
        if (product / rel).exists():
            report.kept.append(rel)
        else:
            (product / rel).parent.mkdir(parents=True, exist_ok=True)
            (product / rel).write_bytes((engine / rel).read_bytes())
            report.written.append(rel)
    write_new(product, PROTECTED_PATHS, protected_paths((engine / PROTECTED_PATHS).read_text()), report)
    for folder in FOLDERS:
        path = product / folder
        if not path.is_dir():
            path.mkdir(parents=True)
            (path / ".gitkeep").write_text("")
    for source, target in SEEDS:
        write_new(product, target, (library / source).read_text(), report)
    write_new(product, TRACE_PREFIXES[0], TRACE_PREFIXES[1], report)
    # 4. the product's own files
    write_new(product, "AGENTS.md", agents_file(template(AGENTS_NEUTRAL), options), report)
    write_new(product, CONSTITUTION_DRAFT, constitution_draft(template(CONSTITUTION_NEUTRAL), options), report)
    write_new(product, DELEGATION, delegation_record(options, today), report)
    return report


def add_arguments(parser) -> None:
    """The init command's options, on the parser sdd_engine.main makes for it."""
    parser.add_argument("--from", dest="engine", required=True, help="the engine checkout at the version to install")
    parser.add_argument("--into", dest="product", required=True, help="the new product's folder (made if missing)")
    parser.add_argument("--name", required=True, help="the product's name, e.g. Fieldnotes")
    parser.add_argument("--owner-github", required=True, help="the product owner's GitHub login")
    parser.add_argument("--owner-name", required=True, help="the product owner's name, as approvals record it")
    parser.add_argument("--delegate-github", required=True,
                        help="the login the gate policy approves as (an agent account the owner names, e.g. claude-coordinator)")
    parser.add_argument("--delegate-name", required=True, help="that account's display name")
    parser.add_argument("--expires", required=True, help="YYYY-MM-DD: the delegation stops counting after this day")
    parser.add_argument("--slug", default="", help="lower-case name for the bucket prefix and the browser variable (default: from --name)")
    parser.add_argument("--region", default="australia-southeast1", help="the Cloud Run region")
    parser.add_argument("--base-branch", default="main")
    parser.add_argument("--bucket-prefix", default="", help="the product's folder in a shared bucket (default: the slug)")


def options_from(args) -> ProductOptions:
    return ProductOptions(name=args.name, owner_github=args.owner_github, owner_name=args.owner_name,
                          delegate_github=args.delegate_github, delegate_name=args.delegate_name,
                          expires=args.expires, slug=args.slug, region=args.region,
                          base_branch=args.base_branch, bucket_prefix=args.bucket_prefix)
