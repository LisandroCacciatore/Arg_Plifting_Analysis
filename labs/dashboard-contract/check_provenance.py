#!/usr/bin/env python
"""Verifica la procedencia de producción de assets/data/data.json.

Comprueba que el archivo exista, no contenga marcadores de datos de ejemplo,
declare los metadatos mínimos esperados, sea suficientemente reciente, haya
sido generado por scripts/refresh_data.py y coincida con los conteos de
_meta.consultas.

Uso:
    python labs/dashboard-contract/check_provenance.py
    python labs/dashboard-contract/check_provenance.py --data-path ruta/a/data.json
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent.parent
DEFAULT_DATA_PATH = RAIZ / "assets" / "data" / "data.json"

MAX_AGE_DAYS = 30
EXPECTED_GENERATOR = "scripts/refresh_data.py"
REQUIRED_META_KEYS = (
    "generado_por",
    "ultima_actualizacion",
    "fuente_sql",
    "consultas",
)
SAMPLE_MARKERS = (
    "sample",
    "demo",
    "example",
    "fixture",
    "mock",
    "test",
    "lorem",
    "dummy",
    "placeholder",
)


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


def _parse_date(raw: Any) -> date | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    try:
        return date.fromisoformat(text)
    except ValueError:
        pass
    try:
        normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
        return datetime.fromisoformat(normalized).date()
    except ValueError:
        return None


def _compute_canonical_sha256(payload: dict[str, Any]) -> str:
    clean = copy.deepcopy(payload)
    if isinstance(clean.get("_meta"), dict):
        clean["_meta"].pop("content_hash", None)
    encoded = json.dumps(clean, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def run_checks(data_path: Path) -> bool:
    """Ejecuta los 7 checks de procedencia en orden. Devuelve True si todo pasa."""
    passed = True

    # 1. El archivo existe y es JSON válido.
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
    _ok(f"Archivo existente y JSON válido: {data_path}")

    meta = payload.get("_meta")
    if not isinstance(meta, dict):
        _fail("Falta el bloque '_meta' o no es un objeto JSON")
        return False

    # 2. _meta.generado_por no contiene marcadores de ejemplo.
    generador = meta.get("generado_por")
    if not isinstance(generador, str) or not generador.strip():
        _fail("_meta.generado_por está ausente o vacío")
        passed = False
    else:
        gen_lower = generador.lower()
        found_markers = [m for m in SAMPLE_MARKERS if m in gen_lower]
        if found_markers:
            _fail(
                f"_meta.generado_por contiene marcador(es) de ejemplo "
                f"{found_markers}: {generador!r}"
            )
            passed = False
        else:
            _ok("_meta.generado_por sin marcadores de ejemplo")

    # 3. _meta tiene las claves mínimas.
    missing_keys = [k for k in REQUIRED_META_KEYS if k not in meta]
    if missing_keys:
        _fail(f"Faltan claves mínimas en _meta: {missing_keys}")
        passed = False
    else:
        _ok(f"_meta contiene las claves mínimas: {', '.join(REQUIRED_META_KEYS)}")

    # 4. _meta.ultima_actualizacion parseable y menor a MAX_AGE_DAYS días.
    raw_updated = meta.get("ultima_actualizacion")
    parsed_date = _parse_date(raw_updated)
    if parsed_date is None:
        _fail(f"_meta.ultima_actualizacion no es una fecha ISO válida: {raw_updated!r}")
        passed = False
    else:
        today = datetime.now(timezone.utc).date()
        age_days = (today - parsed_date).days
        if age_days < 0:
            _fail(
                f"_meta.ultima_actualizacion ({parsed_date.isoformat()}) "
                f"está en el futuro respecto a {today.isoformat()}"
            )
            passed = False
        elif age_days >= MAX_AGE_DAYS:
            _fail(
                f"_meta.ultima_actualizacion ({parsed_date.isoformat()}) tiene "
                f"{age_days} días de antigüedad (límite: < {MAX_AGE_DAYS} días)"
            )
            passed = False
        else:
            _ok(
                f"_meta.ultima_actualizacion ({parsed_date.isoformat()}) tiene "
                f"{age_days} días (< {MAX_AGE_DAYS})"
            )

    # 5. _meta.generado_por == "scripts/refresh_data.py".
    #    Si ya falló el check 2 por ausencia o vacío, no repetir el FAIL.
    if not isinstance(generador, str) or not generador.strip():
        pass  # ya reportado en el check 2
    elif generador != EXPECTED_GENERATOR:
        _fail(
            f"_meta.generado_por debe ser {EXPECTED_GENERATOR!r}, "
            f"se encontró {generador!r}"
        )
        passed = False
    else:
        _ok(f"_meta.generado_por coincide con {EXPECTED_GENERATOR!r}")

    # 6. Conteos de _meta.consultas contra el payload.
    consultas = meta.get("consultas")
    if not isinstance(consultas, dict) or not consultas:
        _fail("_meta.consultas está ausente o no es un diccionario no vacío")
        passed = False
    else:
        count_errors: list[str] = []
        for clave, esperado in consultas.items():
            if clave not in payload:
                count_errors.append(f"falta clave '{clave}' declarada en _meta.consultas")
                continue
            valor = payload[clave]
            if isinstance(valor, list):
                if len(valor) != esperado:
                    count_errors.append(
                        f"'{clave}': esperadas {esperado} filas, encontradas {len(valor)}"
                    )
            elif isinstance(valor, dict):
                if esperado != 1:
                    count_errors.append(
                        f"'{clave}' es un objeto; _meta.consultas debe declarar 1, no {esperado}"
                    )
            else:
                count_errors.append(
                    f"'{clave}' tiene tipo inesperado: {type(valor).__name__}"
                )

        if count_errors:
            _fail("Inconsistencia en _meta.consultas: " + "; ".join(count_errors))
            passed = False
        else:
            _ok(f"_meta.consultas coincide con las {len(consultas)} claves del payload")

    # 7. _meta.content_hash (SHA-256) si existe; [WARN] si falta.
    content_hash = meta.get("content_hash")
    if content_hash is None:
        _warn("_meta.content_hash no está presente; se omite verificación SHA-256")
    elif not isinstance(content_hash, str):
        _fail(f"_meta.content_hash tiene tipo inválido: {type(content_hash).__name__}")
        passed = False
    else:
        expected_hex = content_hash.removeprefix("sha256:").strip().lower()
        actual_hex = _compute_canonical_sha256(payload)
        raw_hex = hashlib.sha256(data_path.read_bytes()).hexdigest()
        if expected_hex not in (actual_hex, raw_hex):
            _fail(
                f"_meta.content_hash no coincide (esperado={expected_hex}, "
                f"calculado={actual_hex})"
            )
            passed = False
        else:
            _ok("_meta.content_hash SHA-256 verificado")

    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verifica la procedencia de producción de data.json."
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
