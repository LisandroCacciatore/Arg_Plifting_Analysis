#!/usr/bin/env python
"""Verifica invariantes cruzados entre consultas de data.json y sus metadatos.

Complementa los checks de `labs/dashboard-contract/` (sin duplicar los checks
de `q2_sexo`, orden de `q3_federaciones`, suma porcentual de `q4a_eventos` ni
unicidad/orden de `q5_temporal`).

Cada verificación documenta qué se rompería en el pipeline si el invariante
deja de cumplirse.

Uso:
    python labs/pipeline-integrity/check_cross_query.py
    python labs/pipeline-integrity/check_cross_query.py --data-path ruta/a/data.json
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
README_PATH = RAIZ / "README.md"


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


def check_eventos_declarados(payload: dict[str, Any]) -> bool:
    """Invariante: `q4a_eventos[*].Event` debe cubrir eventos válidos y declarados.

    Nota de reconocimiento: en el esquema real el campo es `Event` (no `evento`).
    Si los tipos de evento esperados no están declarados en `_meta` ni en el
    `README.md`, se emite [WARN] en lugar de [FAIL] para no inventar un catálogo
    cerrado fuera del contrato real. Si falla la presencia de `Event` no vacío,
    hay un bug de mapeo o valores corruptos desde BigQuery.
    """
    q4a = payload.get("q4a_eventos")
    if not isinstance(q4a, list) or not q4a:
        _fail("q4a_eventos está ausente o vacío")
        return False

    eventos = [row.get("Event") for row in q4a if isinstance(row, dict)]
    if len(eventos) != len(q4a) or any(not isinstance(e, str) or not e.strip() for e in eventos):
        _fail("q4a_eventos contiene filas sin campo 'Event' válido")
        return False

    meta = payload.get("_meta", {})
    declarados = meta.get("eventos_esperados") if isinstance(meta, dict) else None
    if isinstance(declarados, list) and declarados:
        faltantes = sorted(set(declarados) - set(eventos))
        if faltantes:
            _fail(f"q4a_eventos.Event no cubre los tipos declarados en _meta: faltan {faltantes}")
            return False
        _ok(f"q4a_eventos.Event cubre todos los tipos declarados en _meta ({len(eventos)})")
        return True

    _warn(
        "q4a_eventos.Event validado con valores no vacíos "
        f"({', '.join(eventos)}), pero ni _meta ni README.md declaran lista cerrada de eventos"
    )
    return True


def check_temporal_cobertura(payload: dict[str, Any]) -> bool:
    """Invariante: `q5_temporal` no puede superar el volumen bruto ni perder cobertura.

    Si `sum(q5_temporal[*].participaciones) > q1_volumen.participaciones_totales`,
    Q5 y Q1 provienen de snapshots distintos o hay doble conteo (Q5 además
    filtra `Date IS NOT NULL`, por lo que siempre debe ser <= total bruto).
    Respecto al año declarado en `_meta.fuente_sql` o `README.md`, en este repo
    ni `_meta.fuente_sql` ni `README.md` fijan un año de corte para la serie, por
    lo que ese contraste se reporta como [WARN].
    """
    q1 = payload.get("q1_volumen")
    q5 = payload.get("q5_temporal")
    meta = payload.get("_meta", {})
    if not isinstance(q1, dict) or "participaciones_totales" not in q1:
        _fail("Falta q1_volumen.participaciones_totales para contrastar q5_temporal")
        return False
    if not isinstance(q5, list) or not q5:
        _fail("q5_temporal está ausente o vacío")
        return False

    total_q1 = q1["participaciones_totales"]
    suma_q5 = sum(row.get("participaciones", 0) for row in q5)
    if suma_q5 > total_q1:
        _fail(
            f"q5_temporal suma {suma_q5} participaciones > q1_volumen={total_q1} "
            "(desfase de snapshot o duplicación)"
        )
        return False

    anios = [row["anio"] for row in q5 if isinstance(row, dict) and "anio" in row]
    fuente_sql = str(meta.get("fuente_sql", "")) if isinstance(meta, dict) else ""
    year_in_source = re.findall(r"\b(19\d{2}|20\d{2})\b", fuente_sql)
    if year_in_source:
        target_year = int(year_in_source[-1])
        if target_year not in anios:
            _fail(f"q5_temporal ({min(anios)}–{max(anios)}) no incluye el año {target_year} de _meta.fuente_sql")
            return False
        _ok(f"q5_temporal incluye el año {target_year} y suma {suma_q5} <= {total_q1}")
        return True

    _warn(
        f"q5_temporal cubre {min(anios)}–{max(anios)} (suma={suma_q5} <= {total_q1}), "
        "sin año de cobertura declarado en _meta.fuente_sql ni README.md"
    )
    return True


def check_federaciones_cota(payload: dict[str, Any]) -> bool:
    """Invariante: `sum(q3_federaciones[*].participaciones) <= q1_volumen.participaciones_totales`.

    Q3 puede mostrar un top-N o agrupar por federación; nunca puede superar el
    total global de Q1. Si lo supera, hay duplicación de filas o las queries se
    ejecutaron sobre tablas/snapshots diferentes.
    """
    q1 = payload.get("q1_volumen")
    q3 = payload.get("q3_federaciones")
    if not isinstance(q1, dict) or "participaciones_totales" not in q1:
        _fail("Falta q1_volumen.participaciones_totales")
        return False
    if not isinstance(q3, list) or not q3:
        _fail("q3_federaciones está ausente o vacío")
        return False

    total_q1 = q1["participaciones_totales"]
    suma_q3 = sum(row.get("participaciones", 0) for row in q3)
    if suma_q3 > total_q1:
        _fail(
            f"sum(q3_federaciones.participaciones)={suma_q3} > "
            f"q1_volumen.participaciones_totales={total_q1}"
        )
        return False

    _ok(f"sum(q3_federaciones.participaciones)={suma_q3} <= q1_volumen={total_q1}")
    return True


def check_particiones_universo(payload: dict[str, Any]) -> bool:
    """Invariante: las particiones del mismo universo coinciden con Q1.

    Todas las queries sin filtros `WHERE` extra (`q4a_eventos`, `q4b_equipamiento`,
    `q7b_edad`, `q8b_ambito`, `q9b_place`, `q10a_total`) deben sumar exactamente
    `q1_volumen.participaciones_totales`. `q6a_peso` filtra `WeightClassKg IS NOT NULL`,
    por lo que debe ser <= `participaciones_totales`. Si falla, una query usó un
    filtro distinto o se refrescó parcialmente (`--solo`) contra otra fecha.
    """
    q1 = payload.get("q1_volumen")
    if not isinstance(q1, dict) or "participaciones_totales" not in q1:
        _fail("Falta q1_volumen.participaciones_totales")
        return False

    total_q1 = q1["participaciones_totales"]
    exact_keys = (
        "q4a_eventos",
        "q4b_equipamiento",
        "q7b_edad",
        "q8b_ambito",
        "q9b_place",
        "q10a_total",
    )
    errors: list[str] = []
    for key in exact_keys:
        rows = payload.get(key)
        if not isinstance(rows, list) or not rows:
            errors.append(f"{key} ausente o vacío")
            continue
        s = sum(r.get("participaciones", 0) for r in rows)
        if s != total_q1:
            errors.append(f"{key} suma {s} != {total_q1}")

    # q6a_peso filtra AND WeightClassKg IS NOT NULL en QueryCapa01.sql
    # (excluye 81 participaciones sin categoría de peso registrada); por eso <=.
    q6 = payload.get("q6a_peso")
    if isinstance(q6, list) and q6:
        s_q6 = sum(r.get("participaciones", 0) for r in q6)
        if s_q6 > total_q1:
            errors.append(f"q6a_peso suma {s_q6} > {total_q1}")
    else:
        errors.append("q6a_peso ausente o vacío")

    if errors:
        _fail("Desajuste entre particiones y q1_volumen: " + "; ".join(errors))
        return False

    _ok(
        "Particiones exhaustivas coinciden con q1_volumen="
        f"{total_q1} (y q6a_peso <= {total_q1})"
    )
    return True


def check_meta_total_filas(payload: dict[str, Any]) -> bool:
    """Invariante: `_meta.total_filas == sum(_meta.consultas.values())`.

    Nota de reconocimiento: en `scripts/refresh_data.py`, `_meta.total_filas`
    contabiliza las filas agregadas serializadas en `data.json` (203), no las
    participaciones brutas de BigQuery (`q1_volumen.participaciones_totales`,
    11514). Si no coincide con `sum(_meta.consultas.values())`, `_meta` quedó
    inconsistente por edición manual o serialización parcial.
    """
    meta = payload.get("_meta")
    if not isinstance(meta, dict):
        _fail("Falta _meta")
        return False
    if "total_filas" not in meta:
        _warn("_meta.total_filas no está presente; se omite verificación")
        return True

    consultas = meta.get("consultas")
    if not isinstance(consultas, dict) or not consultas:
        _fail("Falta _meta.consultas para verificar _meta.total_filas")
        return False

    esperado = sum(consultas.values())
    actual = meta["total_filas"]
    if actual != esperado:
        _fail(
            f"_meta.total_filas={actual} != sum(_meta.consultas.values())={esperado}"
        )
        return False

    _ok(f"_meta.total_filas={actual} coincide con sum(_meta.consultas.values())={esperado}")
    return True


def run_checks(data_path: Path) -> bool:
    """Ejecuta todos los invariantes cruzados. Devuelve True si no hay [FAIL]."""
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
        check_eventos_declarados(payload),
        check_temporal_cobertura(payload),
        check_federaciones_cota(payload),
        check_particiones_universo(payload),
        check_meta_total_filas(payload),
    ]
    return all(results)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verifica invariantes cruzados entre consultas y metadatos de data.json."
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
