"""The image's secret-scan config: gitleaks' default rules, with the generic-api-key rule turned
off only for the vendor files the owner allowed on 8 Dec 2026 (spec FR-04; tasks T004;
implementation-notes.md T004).

The key-like values are random and made at run time, so no secret-looking text is committed.
The /usr paths in the config cannot be made on a laptop; the image's self-test covers them.

gitleaks skips a value with a common word inside it ("auto", "form" and the like). A random
token_urlsafe value has one now and then, so these tests failed about 1 run in 60 (11 Dec 2026, T105).
`key_like` puts a digit between every two letters, and uses no vowels, so no word can appear.
"""
import json
import secrets
import shutil
import string
import subprocess

import pytest
from conftest import MODULE_DIR

CONFIG = MODULE_DIR / "image" / "gitleaks-image.toml"
CHROMIUM_MANIFEST = ("ms-playwright/chromium-1255/chrome-linux-arm64/resources/accessibility/"
                     "reading_mode_gdocs_helper_manifest.json")

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")


def findings(folder):
    """Scan a folder with the image config and return (rule, file) for each finding."""
    report = folder.parent / "report.json"
    subprocess.run(["gitleaks", "dir", str(folder), "--config", str(CONFIG), "--no-banner", "--redact",
                    "--log-level", "error", "--report-format", "json", "--report-path", str(report)],
                   capture_output=True, text=True)
    return [(item["RuleID"], item["File"]) for item in json.loads(report.read_text())]


CONSONANTS = "".join(letter for letter in string.ascii_letters if letter.lower() not in "aeiouy")


def key_like(pairs: int) -> str:
    """A random key of `pairs` consonant-digit pairs: high in entropy, with no word that gitleaks would skip."""
    return "".join(secrets.choice(CONSONANTS) + secrets.choice(string.digits) for _ in range(pairs))


def manifest_with_a_key():
    return json.dumps({"name": "Probe", "key": key_like(32)}, indent=1)


def test_a_key_in_an_ordinary_file_is_found(tmp_path):
    scanned = tmp_path / "scanned"
    (scanned / "opt" / "sdd-cloud").mkdir(parents=True)
    (scanned / "opt" / "sdd-cloud" / "settings.py").write_text(f'api_key = "{key_like(16)}"\n')
    assert [rule for rule, _ in findings(scanned)] == ["generic-api-key"]


def test_the_chromium_reading_mode_manifest_is_allowed(tmp_path):
    scanned = tmp_path / "scanned"
    manifest = scanned / CHROMIUM_MANIFEST
    manifest.parent.mkdir(parents=True)
    manifest.write_text(manifest_with_a_key())
    assert findings(scanned) == []


def test_the_same_key_in_another_chromium_file_is_found(tmp_path):
    scanned = tmp_path / "scanned"
    other = scanned / CHROMIUM_MANIFEST.replace("reading_mode_gdocs_helper", "other_extension")
    other.parent.mkdir(parents=True)
    other.write_text(manifest_with_a_key())
    assert [rule for rule, _ in findings(scanned)] == ["generic-api-key"]
