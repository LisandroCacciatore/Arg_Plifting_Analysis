#!/usr/bin/env python
"""Verifica la integridad del registro entre SQL, _meta y el payload de data.json.

Comprueba que las fuentes SQL declaradas en `_meta.fuente_sql` existan en disco,
que cada clave de `_meta.consultas` corresponda 1 a 1 con un marcador
`-- @data-key:` del SQL fuente y detecta archivos o queries huérfanas en
`SQL/phase_2_core/`.

La extracción de marcadores es independiente de `scripts/refresh_data.py` para
mantener independencia del oráculo de test.

Uso:
    python labs/pipeline-integrity/check_registry.py
    python labs/pipeline-integrity/check_registry.py --data-path ruta/a/data.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent.parent
DEFAULT_DATA_PATH = RAIZ / "assets" / "data" / "data.json"
PHASE_2_DIR = RAIZ / "SQL" / "phase_2_core"

MARKER_RE = re.compile(r"^--\s*@data-key:\s*([A-Za-z0-9_]+)\s*$")
SELECT_RE = re.compile(r"^\s*SELECT\b", re.IGNORECASE)


def _ok(msg: str) -> None:
    print(f"[ OK ] {msg}")


def _fail(msg: str) -> None:
    print(f"[FAIL] {msg}")


def _warn(msg: str) -> None:
    print(f"[WARN] {msg}")


def _resolve_path(cli_path: str | None) -> Path:
    if cli_path:
        return Path(cli_path)
    env_path = os.environ.get("DATA_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DATA_PATH


def _normalize_fuente_sql(raw: Any) -> list[str] | None:
    if isinstance(raw, str) and raw.strip():
        return [raw.strip()]
    if isinstance(raw, list) and raw and all(isinstance(x, str) and x.strip() for x in raw):
        return [x.strip() for x in raw]
    return None


def _scan_sql_file(sql_path: Path) -> tuple[list[str], int]:
    """Devuelve (claves_marcadas, total_selects) de un archivo .sql."""
    lines = sql_path.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    keys: list[str] = []
    total_selects = 0
    for line in lines:
        stripped = line.strip()
        m = MARKER_RE.match(stripped)
        if m:
            keys.append(m.group(1))
        if SELECT_RE.match(line):
            total_selects += 1
    return keys, total_selects


def run_checks(data_path: Path) -> bool:
    """Ejecuta los checks de registro en orden. Devuelve True si no hay [FAIL]."""
    passed = True

    if not data_path.is_file():
        _fail(f"No existe el archivo de datos: {data_path}")
        return False

    try:
        payload = json.loads(data_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _fail(f"No se pudo leer JSON válido en {data_path}: {exc}")
        return False

    if not isinstance(payload, dict) or not isinstance(payload.get("_meta"), dict):
        _fail("Falta el bloque '_meta' en el archivo JSON")
        return False

    meta = payload["_meta"]

    # 1. _meta.fuente_sql existe y no está vacío (en el repo es un string; también admite lista).
    fuentes = _normalize_fuente_sql(meta.get("fuente_sql"))
    if fuentes is None:
        _fail("_meta.fuente_sql está ausente, vacío o tiene tipo inválido")
        return False
    tipo_fuente = "str" if isinstance(meta.get("fuente_sql"), str) else "list"
    _ok(f"_meta.fuente_sql declarado ({tipo_fuente}, {len(fuentes)} entrada/s): {fuentes}")

    # 2. Cada entrada de _meta.fuente_sql existe en disco.
    sql_paths: list[Path] = []
    missing_files: list[str] = []
    for rel in fuentes:
        candidate = (RAIZ / rel).resolve()
        if candidate.is_file():
            sql_paths.append(candidate)
        else:
            missing_files.append(rel)

    if missing_files:
        _fail(f"Rutas declaradas en _meta.fuente_sql que no existen en disco: {missing_files}")
        passed = False
    else:
        _ok(f"Todas las rutas de _meta.fuente_sql existen en disco ({len(sql_paths)} archivo/s)")

    # 3. Coherencia 1 a 1 entre _meta.consultas y los marcadores -- @data-key: del SQL.
    consultas = meta.get("consultas")
    if not isinstance(consultas, dict) or not consultas:
        _fail("_meta.consultas está ausente o vacío")
        passed = False
        consultas_keys: set[str] = set()
    else:
        consultas_keys = set(consultas.keys())

    declared_keys: list[str] = []
    total_selects = 0
    for path in sql_paths:
        keys, selects = _scan_sql_file(path)
        declared_keys.extend(keys)
        total_selects += selects

    duplicates = sorted({k for k in declared_keys if declared_keys.count(k) > 1})
    if duplicates:
        _fail(f"Marcadores @data-key duplicados en el SQL: {duplicates}")
        passed = False

    sql_keys_set = set(declared_keys)
    sin_sql = sorted(consultas_keys - sql_keys_set)
    sin_meta = sorted(sql_keys_set - consultas_keys)
    sin_payload = sorted(k for k in consultas_keys if k not in payload)

    if sin_sql or sin_meta or sin_payload:
        detalles: list[str] = []
        if sin_sql:
            detalles.append(f"claves en _meta.consultas sin @data-key en SQL: {sin_sql}")
        if sin_meta:
            detalles.append(f"@data-key en SQL ausentes en _meta.consultas: {sin_meta}")
        if sin_payload:
            detalles.append(f"claves en _meta.consultas ausentes del payload: {sin_payload}")
        _fail("Desajuste registro SQL ↔ _meta.consultas: " + "; ".join(detalles))
        passed = False
    elif sql_paths:
        _ok(
            f"Mapeo 1 a 1 verificado: {len(consultas_keys)} claves en _meta.consultas "
            f"coinciden con {len(declared_keys)} @data-key en {len(sql_paths)} archivo(s) SQL"
        )

    # 4. Detección de huérfanos en SQL/phase_2_core/ (archivos .sql y SELECTs sin @data-key).
    if PHASE_2_DIR.is_dir():
        disk_sqls = sorted(p.resolve() for p in PHASE_2_DIR.glob("*.sql"))
        referenced_set = set(sql_paths)
        orphan_files = [
            str(p.relative_to(RAIZ).as_posix()) for p in disk_sqls if p not in referenced_set
        ]
        deprecated_dir = PHASE_2_DIR / "deprecated"
        if orphan_files:
            msg = (
                f"Archivos .sql en SQL/phase_2_core/ no referenciados en _meta.fuente_sql: "
                f"{orphan_files}"
            )
            if not deprecated_dir.is_dir():
                msg += " (sin carpeta deprecated/)"
            _warn(msg)
        else:
            _ok("Sin archivos .sql huérfanos en SQL/phase_2_core/")

        unexported = total_selects - len(declared_keys)
        if unexported > 0:
            _warn(
                f"{unexported} sentencia(s) SELECT en el SQL sin marcador @data-key "
                f"(queries exploratorias/documentadas no exportadas; sin carpeta deprecated/)"
            )
        elif sql_paths:
            _ok("Todas las sentencias SELECT del SQL están exportadas con @data-key")
    else:
        _warn(f"No existe el directorio {PHASE_2_DIR}")

    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verifica la integridad del registro entre SQL, _meta y data.json."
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
