#!/usr/bin/env python
"""Verifica el contrato de esquema entre los SELECT del SQL y las claves de data.json.

Extrae cada query marcada con `-- @data-key: <clave>` desde los archivos
declarados en `_meta.fuente_sql`, parsea las columnas/alias de su cláusula
`SELECT ... FROM` con lógica simple y las compara contra las claves del JSON.

Limitaciones conocidas del parser ligero (no es un parser SQL completo):
- No soporta CTEs (`WITH ...`), subconsultas en la lista de proyección del
  `SELECT`, `SELECT *`, ni comillas invertidas/dobles con espacios en alias.
- Asume que cada query marcada tiene una única cláusula principal `SELECT ... FROM`
  y que las comas separadoras viven fuera de paréntesis, bloques `CASE ... END`
  y literales entre comillas simples.

La extracción es independiente de `scripts/refresh_data.py`.

Uso:
    python labs/pipeline-integrity/check_schema_contract.py
    python labs/pipeline-integrity/check_schema_contract.py --data-path ruta/a/data.json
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

MARKER_RE = re.compile(r"^--\s*@data-key:\s*([A-Za-z0-9_]+)\s*$")
SHAPE_RE = re.compile(r"^--\s*@data-shape:\s*(object|list)\s*$")
SELECT_KW_RE = re.compile(r"\bSELECT\b", re.IGNORECASE)
ALIAS_RE = re.compile(r"\bAS\s+([A-Za-z_][A-Za-z0-9_]*)\s*$", re.IGNORECASE)
BARE_COL_RE = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*\.)?([A-Za-z_][A-Za-z0-9_]*)$")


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


def _normalize_fuente_sql(raw: Any) -> list[str] | None:
    if isinstance(raw, str) and raw.strip():
        return [raw.strip()]
    if isinstance(raw, list) and raw and all(isinstance(x, str) and x.strip() for x in raw):
        return [x.strip() for x in raw]
    return None


def _extract_marked_queries(sql_text: str) -> dict[str, str]:
    """Mapea cada `@data-key` a su sentencia SQL terminada en ';'."""
    lines = sql_text.replace("\r\n", "\n").split("\n")
    queries: dict[str, str] = {}
    current_key: str | None = None
    buffer: list[str] = []

    for line in lines:
        stripped = line.strip()
        m_key = MARKER_RE.match(stripped)
        if m_key:
            current_key = m_key.group(1)
            buffer = []
            continue
        if SHAPE_RE.match(stripped):
            continue
        if current_key is None:
            continue
        if not buffer and not stripped.upper().startswith("SELECT"):
            continue
        buffer.append(line)
        if stripped.endswith(";"):
            queries[current_key] = "\n".join(buffer)
            current_key = None
            buffer = []
    return queries


def _split_top_level_commas(projection: str) -> list[str]:
    """Divide la lista del SELECT por comas al nivel raíz (fuera de () y CASE..END)."""
    items: list[str] = []
    current: list[str] = []
    paren_depth = 0
    case_depth = 0
    in_single_quote = False
    i = 0
    n = len(projection)

    while i < n:
        ch = projection[i]
        if in_single_quote:
            current.append(ch)
            if ch == "'":
                in_single_quote = False
            i += 1
            continue

        if ch == "'":
            in_single_quote = True
            current.append(ch)
            i += 1
            continue

        if ch == "(":
            paren_depth += 1
            current.append(ch)
            i += 1
            continue
        if ch == ")":
            paren_depth = max(0, paren_depth - 1)
            current.append(ch)
            i += 1
            continue

        if paren_depth == 0 and (ch.isalpha() or ch == "_"):
            word_match = re.match(r"[A-Za-z_][A-Za-z0-9_]*", projection[i:])
            if word_match:
                word = word_match.group(0)
                upper = word.upper()
                if upper == "CASE":
                    case_depth += 1
                elif upper == "END" and case_depth > 0:
                    case_depth -= 1
                current.append(word)
                i += len(word)
                continue

        if ch == "," and paren_depth == 0 and case_depth == 0:
            item = "".join(current).strip()
            if item:
                items.append(item)
            current = []
            i += 1
            continue

        current.append(ch)
        i += 1

    tail = "".join(current).strip()
    if tail:
        items.append(tail)
    return items


def _find_top_level_from(sql: str, start: int) -> int:
    """Encuentra la posición del FROM principal (fuera de paréntesis y comillas)."""
    paren_depth = 0
    in_single_quote = False
    i = start
    n = len(sql)
    while i < n:
        ch = sql[i]
        if in_single_quote:
            if ch == "'":
                in_single_quote = False
            i += 1
            continue
        if ch == "'":
            in_single_quote = True
            i += 1
            continue
        if ch == "(":
            paren_depth += 1
            i += 1
            continue
        if ch == ")":
            paren_depth = max(0, paren_depth - 1)
            i += 1
            continue
        if paren_depth == 0 and (ch.isalpha() or ch == "_"):
            m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", sql[i:])
            if m:
                word = m.group(0)
                if word.upper() == "FROM":
                    return i
                i += len(word)
                continue
        i += 1
    return -1


def extract_select_columns(sql: str) -> list[str]:
    """Extrae los nombres de columna/alias de la proyección SELECT ... FROM."""
    # Quitar comentarios de línea `-- ...` antes de buscar SELECT / FROM.
    cleaned = re.sub(r"--[^\n]*", " ", sql)
    m_sel = SELECT_KW_RE.search(cleaned)
    if not m_sel:
        raise ValueError("No se encontró cláusula SELECT")
    from_pos = _find_top_level_from(cleaned, m_sel.end())
    if from_pos == -1:
        raise ValueError("No se encontró cláusula FROM al nivel principal")

    projection = cleaned[m_sel.end():from_pos].strip()
    if projection.upper().startswith("DISTINCT "):
        projection = projection[9:].strip()

    cols: list[str] = []
    for item in _split_top_level_commas(projection):
        alias_match = ALIAS_RE.search(item)
        if alias_match:
            cols.append(alias_match.group(1))
            continue
        col_match = BARE_COL_RE.match(item.strip())
        if col_match:
            cols.append(col_match.group(1))
            continue
        raise ValueError(f"No se pudo deducir alias/columna en expresión: {item!r}")
    return cols


def run_checks(data_path: Path) -> bool:
    """Compara columnas SQL vs claves JSON para cada entrada de _meta.consultas."""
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
    fuentes = _normalize_fuente_sql(meta.get("fuente_sql"))
    if fuentes is None:
        _fail("_meta.fuente_sql está ausente o vacío")
        return False

    consultas = meta.get("consultas")
    if not isinstance(consultas, dict) or not consultas:
        _fail("_meta.consultas está ausente o vacío")
        return False

    sql_queries: dict[str, str] = {}
    for rel in fuentes:
        path = (RAIZ / rel).resolve()
        if not path.is_file():
            _fail(f"No existe el archivo SQL declarado en _meta.fuente_sql: {rel}")
            return False
        sql_queries.update(_extract_marked_queries(path.read_text(encoding="utf-8")))

    passed = True
    for key in consultas:
        if key not in sql_queries:
            _fail(f"{key}: no tiene marcador -- @data-key: {key} en el SQL fuente")
            passed = False
            continue
        if key not in payload:
            _fail(f"{key}: falta en el payload JSON")
            passed = False
            continue

        value = payload[key]
        if isinstance(value, dict):
            json_cols = list(value.keys())
        elif isinstance(value, list) and value and isinstance(value[0], dict):
            json_cols = list(value[0].keys())
        else:
            _fail(f"{key}: el payload está vacío o no es objeto/lista de objetos")
            passed = False
            continue

        try:
            sql_cols = extract_select_columns(sql_queries[key])
        except ValueError as exc:
            _fail(f"{key}: error al parsear columnas del SELECT ({exc})")
            passed = False
            continue

        sql_set = set(sql_cols)
        json_set = set(json_cols)
        faltan_en_json = sorted(sql_set - json_set)
        sobran_en_json = sorted(json_set - sql_set)

        if faltan_en_json or sobran_en_json:
            partes: list[str] = []
            if faltan_en_json:
                partes.append(f"en SQL pero faltan en JSON (posible bug de serialización): {faltan_en_json}")
            if sobran_en_json:
                partes.append(f"en JSON pero ausentes en SQL (posible drift): {sobran_en_json}")
            _fail(f"{key}: " + "; ".join(partes))
            passed = False
        else:
            _ok(f"{key}: esquema coincide ({len(sql_cols)} columnas: {', '.join(sql_cols)})")

    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verifica el contrato de columnas entre el SQL fuente y data.json."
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
