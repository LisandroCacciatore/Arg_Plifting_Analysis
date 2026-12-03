"""Tests de contrato del dashboard: procedencia y consistencia de data.json."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).parent.parent / "labs" / "dashboard-contract"
ROOT = Path(__file__).parent.parent
REAL = ROOT / "assets" / "data" / "data.json"
FIXTURE = LAB / "fixtures" / "data_sample.json"


def _run(script: str, data_path: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["DATA_PATH"] = str(data_path)
    return subprocess.run(
        [sys.executable, str(LAB / script)],
        capture_output=True,
        text=True,
        env=env,
        cwd=ROOT,
    )


def test_provenance_real_data():
    r = _run("check_provenance.py", REAL)
    assert r.returncode == 0, r.stdout + r.stderr


def test_consistency_real_data():
    r = _run("check_consistency.py", REAL)
    assert r.returncode == 0, r.stdout + r.stderr


def test_provenance_rejects_sample():
    r = _run("check_provenance.py", FIXTURE)
    assert r.returncode != 0
    assert "[FAIL]" in r.stdout


def test_consistency_rejects_sample():
    r = _run("check_consistency.py", FIXTURE)
    assert r.returncode != 0
    assert "[FAIL]" in r.stdout
