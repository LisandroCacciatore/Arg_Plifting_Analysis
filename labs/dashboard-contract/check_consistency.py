#!/usr/bin/env python
"""Verifica la consistencia matemática y estructural interna de data.json.

Recalcula proporciones, totales y ordenamientos de forma independiente al
pipeline de generación y los contrasta contra los valores serializados.

La reimplementación es intencional. Si importás funciones desde `refresh_data.py`,
el test se vuelve tautológico (test oracle independence).

Uso:
    python labs/dashboard-contract/check_consistency.py
    python labs/dashboard-contract/check_consistency.py --data-path ruta/a/data.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent.parent
DEFAULT_DATA_PATH = RAIZ / "assets" / "data" / "data.json"

TOLERANCE_PCT = 0.05
TOLERANCE_SUM_PCT = 0.1


def _ok(msg: str) -> None:
    print(f"[ OK ] {msg}")


def _fail(msg: str) -> None:
    print(f"[FAIL] {msg}")


def _resolve_path(cli_path: str | None) -> Path:
    if cli_path:
        return Path(cli_path)
    env_path = os.environ.get("DATA_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DATA_PATH


def _check_percentages(
    rows: list[dict[str, Any]],
    total: int | float,
    label_key: str,
    section: str,
) -> list[str]:
    """Recalcula porcentaje = participaciones / total * 100 y compara contra el campo."""
    errors: list[str] = []
    if total <= 0:
        return [f"{section}: el total de participaciones debe ser > 0 (recibido {total})"]

    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"{section}[{idx}]: fila no es un objeto")
            continue
        if "participaciones" not in row or "porcentaje" not in row:
            errors.append(f"{section}[{idx}]: falta 'participaciones' o 'porcentaje'")
            continue
        part = row["participaciones"]
        pct = row["porcentaje"]
        expected_pct = (part / total) * 100.0
        diff = abs(pct - expected_pct)
        if diff > TOLERANCE_PCT:
            name = row.get(label_key, f"ítem {idx}")
            errors.append(
                f"{section} ({name}): porcentaje={pct}, recalculado={expected_pct:.4f} "
                f"(diferencia {diff:.4f} > {TOLERANCE_PCT})"
            )
    return errors


def check_sexo(payload: dict[str, Any]) -> bool:
    """Valida suma de q2_sexo contra q1_volumen y consistencia porcentual."""
    q1 = payload.get("q1_volumen")
    q2 = payload.get("q2_sexo")
    if not isinstance(q1, dict) or "participaciones_totales" not in q1:
        _fail("check_sexo: falta q1_volumen.participaciones_totales")
        return False
    if not isinstance(q2, list) or not q2:
        _fail("check_sexo: q2_sexo está ausente o vacío")
        return False

    total = q1["participaciones_totales"]
    try:
        suma_sexo = sum(row["participaciones"] for row in q2)
    except (KeyError, TypeError) as exc:
        _fail(f"check_sexo: estructura inválida en q2_sexo ({exc})")
        return False

    if suma_sexo != total:
        _fail(
            f"check_sexo: suma(q2_sexo.participaciones)={suma_sexo} != "
            f"q1_volumen.participaciones_totales={total}"
        )
        return False

    pct_errors = _check_percentages(q2, total, "Sex", "q2_sexo")
    if pct_errors:
        _fail("check_sexo: " + "; ".join(pct_errors))
        return False

    _ok(f"check_sexo: suma={suma_sexo} coincide con total={total} y porcentajes válidos")
    return True


def check_federaciones(payload: dict[str, Any]) -> bool:
    """Valida porcentajes de q3_federaciones y orden descendente por participaciones."""
    q1 = payload.get("q1_volumen")
    q3 = payload.get("q3_federaciones")
    if not isinstance(q1, dict) or "participaciones_totales" not in q1:
        _fail("check_federaciones: falta q1_volumen.participaciones_totales")
        return False
    if not isinstance(q3, list) or not q3:
        _fail("check_federaciones: q3_federaciones está ausente o vacío")
        return False

    total = q1["participaciones_totales"]
    try:
        participaciones = [row["participaciones"] for row in q3]
    except (KeyError, TypeError) as exc:
        _fail(f"check_federaciones: estructura inválida en q3_federaciones ({exc})")
        return False

    if participaciones != sorted(participaciones, reverse=True):
        _fail("check_federaciones: q3_federaciones no está ordenada descendentemente por participaciones")
        return False

    pct_errors = _check_percentages(q3, total, "Federation", "q3_federaciones")
    if pct_errors:
        _fail("check_federaciones: " + "; ".join(pct_errors))
        return False

    _ok(f"check_federaciones: {len(q3)} federaciones ordenadas descendente y porcentajes válidos")
    return True


def check_eventos(payload: dict[str, Any]) -> bool:
    """Valida que la suma porcentual de q4a_eventos sea ~100%."""
    q4a = payload.get("q4a_eventos")
    if not isinstance(q4a, list) or not q4a:
        _fail("check_eventos: q4a_eventos está ausente o vacío")
        return False

    try:
        suma_pct = sum(row["porcentaje"] for row in q4a)
    except (KeyError, TypeError) as exc:
        _fail(f"check_eventos: estructura inválida en q4a_eventos ({exc})")
        return False

    diff = abs(suma_pct - 100.0)
    if diff > TOLERANCE_SUM_PCT:
        _fail(
            f"check_eventos: suma(q4a_eventos.porcentaje)={suma_pct:.2f}% "
            f"(diferencia respecto a 100%: {diff:.2f} > {TOLERANCE_SUM_PCT})"
        )
        return False

    _ok(f"check_eventos: suma de porcentajes = {suma_pct:.2f}% (dentro de ±{TOLERANCE_SUM_PCT})")
    return True


def check_temporal(payload: dict[str, Any]) -> bool:
    """Valida que q5_temporal tenga años únicos y ordenados ascendentemente."""
    q5 = payload.get("q5_temporal")
    if not isinstance(q5, list) or not q5:
        _fail("check_temporal: q5_temporal está ausente o vacío")
        return False

    try:
        anios = [row["anio"] for row in q5]
    except (KeyError, TypeError) as exc:
        _fail(f"check_temporal: estructura inválida en q5_temporal ({exc})")
        return False

    if len(anios) != len(set(anios)):
        _fail("check_temporal: existen años duplicados en q5_temporal")
        return False

    if anios != sorted(anios):
        _fail("check_temporal: q5_temporal no está ordenado ascendentemente por 'anio'")
        return False

    _ok(f"check_temporal: {len(anios)} años únicos y ordenados ascendentemente ({anios[0]}–{anios[-1]})")
    return True


def run_checks(data_path: Path) -> bool:
    """Ejecuta todos los checks de consistencia. Devuelve True si todos pasan."""
    if not data_path.is_file():
        _fail(f"No existe el archivo de datos: {data_path}")
        return False
    try:
        payload = json.loads(data_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _fail(f"No se pudo leer JSON válido en {data_path}: {exc}")
        return False
    if not isinstance(payload, dict):
        _fail(f"El contenido raíz de {data_path} debe ser un objeto JSON")
        return False

    results = [
        check_sexo(payload),
        check_federaciones(payload),
        check_eventos(payload),
        check_temporal(payload),
    ]
    return all(results)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verifica la consistencia matemática interna de data.json."
    )
    parser.add_argument(
        "--data-path",
        help="Ruta al archivo data.json a verificar (por defecto $DATA_PATH o assets/data/data.json).",
    )
    args = parser.parse_args(argv)
    data_path = _resolve_path(args.data_path)

    if not run_checks(data_path):
        raise SystemExit(1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
