"""Tests de integridad del pipeline local: registro, esquema e invariantes cruzados."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).parent.parent / "labs" / "pipeline-integrity"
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


@pytest.mark.parametrize(
    "script",
    [
        "check_registry.py",
        "check_schema_contract.py",
        "check_cross_query.py",
    ],
)
def test_pipeline_integrity_real_data(script: str):
    """Los 3 checks pasan con código 0 contra assets/data/data.json real."""
    r = _run(script, REAL)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize(
    "script",
    [
        "check_registry.py",
        "check_schema_contract.py",
        "check_cross_query.py",
    ],
)
def test_pipeline_integrity_rejects_broken_fixture(script: str):
    """Los 3 checks rechazan el fixture roto con [FAIL] y código != 0."""
    r = _run(script, FIXTURE)
    assert r.returncode != 0
    assert "[FAIL]" in r.stdout


def test_schema_contract_detects_column_drift(tmp_path: Path):
    """Verifica que check_schema_contract detecte drift de columnas contra el SQL real."""
    data = json.loads(REAL.read_text(encoding="utf-8"))
    for row in data["q4a_eventos"]:
        row["evento"] = row.pop("Event")

    drifted = tmp_path / "data_drift.json"
    drifted.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    r = _run("check_schema_contract.py", drifted)
    assert r.returncode != 0
    assert "[FAIL]" in r.stdout
    assert "Event" in r.stdout and "evento" in r.stdout
