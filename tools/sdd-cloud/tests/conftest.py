"""Shared test setup for sdd-cloud (tools/sdd-cloud/docs/tasks.md).

The tests import the `sdd_cloud` package from the module folder, so that folder goes on the
import path here. FIXTURES points at the files the tests read.
"""
import sys
from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"

sys.path.insert(0, str(MODULE_DIR))
