"""Keep secrets out of what a job uploads (spec FR-34, NFR-03; plan section 6, step 12).

Two parts:
- Removing: the Claude credential's value is replaced in the log, the audit events and the
  outcome, so a tool that printed its environment does not carry the key to the bucket.
- Scanning: the commits and the state archive cannot be edited, so gitleaks scans them, and they
  are also searched for the credential itself, whose shape gitleaks may have no rule for. Any
  finding means the job holds every output back (the caller sends them to quarantine).

The stage cannot turn the scan off: gitleaks reads its config from the base commit, never from the
stage's files, ignores `gitleaks:allow` comments, and reads no `.gitleaksignore`.
"""
from __future__ import annotations

import json
import subprocess
import tarfile
from dataclasses import asdict, dataclass
from pathlib import Path

from sdd_cloud.credentials import CREDENTIALS_BY_MODE, SECRET_BY_MODE
from sdd_cloud.gitops import GitError, run_git

# The variables whose value is a secret: the first variable of each mode that reads a secret
# (ANTHROPIC_API_KEY and CLAUDE_CODE_OAUTH_TOKEN). Vertex mode uses the service account instead.
SECRET_VARIABLES = tuple(CREDENTIALS_BY_MODE[mode][0] for mode, secret in SECRET_BY_MODE.items() if secret)

# The rule name recorded when the credential's own value is found in a commit or the archive.
CREDENTIAL_RULE = "claude-credential"

# Used when the base commit has no .gitleaks.toml: gitleaks' own default rules.
DEFAULT_RULES = b"[extend]\nuseDefault = true\n"


class ScanError(RuntimeError):
    """The scan could not run, so nothing may be uploaded."""


@dataclass(frozen=True)
class Finding:
    """One secret found: the gitleaks rule (or CREDENTIAL_RULE), the file, and the commit if any.
    It never holds the secret itself."""
    rule: str
    file: str
    commit: str = ""

    def as_dict(self) -> dict:
        return asdict(self)

    def text(self) -> str:
        where = f" (commit {self.commit[:12]})" if self.commit else ""
        return f"{self.rule} in {self.file}{where}"


def credential_values(env: dict) -> dict[str, str]:
    """The secret credential variables set in `env`, by name. Empty values are left out."""
    return {name: env[name] for name in SECRET_VARIABLES if env.get(name)}


def redact_text(text: str, credentials: dict[str, str]) -> str:
    for name, value in credentials.items():
        text = text.replace(value, f"[redacted: {name}]")
    return text


def redact_file(path: Path, credentials: dict[str, str]) -> None:
    """Replace each credential's value in the file, in place. Bytes are kept as they are otherwise."""
    data = Path(path).read_bytes()
    for name, value in credentials.items():
        data = data.replace(value.encode(), f"[redacted: {name}]".encode())
    Path(path).write_bytes(data)


def redact_fields(fields, credentials: dict[str, str]):
    """A copy of the outcome's fields with each credential's value replaced in every text value,
    however deep. Numbers, flags and None are kept as they are."""
    if isinstance(fields, str):
        return redact_text(fields, credentials)
    if isinstance(fields, dict):
        return {key: redact_fields(value, credentials) for key, value in fields.items()}
    if isinstance(fields, (list, tuple)):
        return [redact_fields(value, credentials) for value in fields]
    return fields


def scan_config(repo: Path, base_commit: str, folder: Path) -> Path:
    """The gitleaks config to scan with: the base commit's .gitleaks.toml, or the default rules.
    Taken from the commit, so a config the stage wrote is never used."""
    shown = subprocess.run(["git", "show", f"{base_commit}:.gitleaks.toml"], cwd=repo, capture_output=True)
    config = Path(folder) / "gitleaks.toml"
    config.write_bytes(shown.stdout if shown.returncode == 0 else DEFAULT_RULES)
    return config


def scan_commits(bundle: Path, revisions: str, config: Path, folder: Path,
                 credentials: dict[str, str]) -> list[Finding]:
    """Scan the commits in `revisions` (for example `<input head>..sdd/F-001`) of the bundle that
    will be uploaded. A bare clone has no work tree, so no file the stage wrote can change the scan."""
    clone = Path(folder) / "scanned.git"
    try:
        run_git(Path(folder), "clone", "-q", "--bare", str(bundle), str(clone))
    except GitError as error:
        raise ScanError(f"the bundle could not be opened for the scan: {error}") from None
    found = [Finding(item["RuleID"], item["File"], item["Commit"])
             for item in gitleaks(["git", str(clone), "--log-opts", revisions], config, folder, "commits.json")]
    return found + credential_in_commits(clone, revisions, credentials)


def scan_archive(archive: Path, config: Path, folder: Path, credentials: dict[str, str]) -> list[Finding]:
    """Scan the files inside the state archive. gitleaks names each one `<archive>!<member>`."""
    found = [Finding(item["RuleID"], f"state archive: {item['File'].split('!', 1)[-1]}")
             for item in gitleaks(["dir", str(archive), "--max-archive-depth", "1"], config, folder, "archive.json")]
    return found + credential_in_archive(archive, credentials)


def gitleaks(args: list, config: Path, folder: Path, report_name: str) -> list[dict]:
    """Run gitleaks with `config` and return its findings. `folder` holds no .gitleaksignore, and
    allow comments are ignored. --redact keeps secrets out of gitleaks' own output."""
    report = Path(folder) / report_name
    command = ["gitleaks", *args, "--config", str(config), "--no-banner", "--redact", "--log-level", "error",
               "--exit-code", "0", "--ignore-gitleaks-allow", "--gitleaks-ignore-path", str(folder),
               "--report-format", "json", "--report-path", str(report)]
    try:
        done = subprocess.run(command, capture_output=True, text=True)
    except FileNotFoundError:
        raise ScanError("gitleaks is not installed, so the outputs cannot be scanned") from None
    if done.returncode != 0:
        raise ScanError(f"gitleaks {args[0]} failed: {done.stderr.strip()}")
    return json.loads(report.read_text())


def credential_in_commits(clone: Path, revisions: str, credentials: dict[str, str]) -> list[Finding]:
    """Look for each credential's value in the messages and changes of the commits. `--text` shows
    binary files' bytes too. Each commit starts with a NUL byte, which no message or diff holds."""
    values = [value.encode() for value in credentials.values()]
    if not values:
        return []
    done = subprocess.run(["git", "log", "-p", "--text", "--format=%x00%H%n%B", revisions], cwd=clone,
                          capture_output=True)
    if done.returncode != 0:
        raise ScanError(f"git log {revisions} failed: {done.stderr.decode(errors='replace').strip()}")
    found = []
    commit = place = ""
    for line in done.stdout.split(b"\n"):
        if line.startswith(b"\x00"):
            commit, place = line[1:].decode(), "commit message"
        elif line.startswith(b"diff --git "):
            place = line.split(b" b/", 1)[-1].decode(errors="replace")
        if any(value in line for value in values):
            found.append(Finding(CREDENTIAL_RULE, place, commit))
    return list(dict.fromkeys(found))   # once per file and commit, in order


def credential_in_archive(archive: Path, credentials: dict[str, str]) -> list[Finding]:
    """Look for each credential's value in the files inside the state archive, without unpacking it."""
    values = [value.encode() for value in credentials.values()]
    found = []
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            if member.isfile() and any(value in tar.extractfile(member).read() for value in values):
                found.append(Finding(CREDENTIAL_RULE, f"state archive: {member.name}"))
    return found
