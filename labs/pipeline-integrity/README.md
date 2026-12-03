# Pipeline Integrity Lab — Integridad del pipeline

## Problema

En una versión previa del repositorio, `assets/data/data.json` podía contener claves o campos sin trazabilidad clara hacia el SQL que los generaba, o convivir con consultas sin exportar y cambios silenciosos de esquema entre BigQuery y el JSON final. Este laboratorio verifica de forma local y sin credenciales la integridad del tramo `SQL/phase_2_core/*.sql` → `assets/data/data.json`.

## Qué valida

| Capa | Pregunta que responde | Script |
|---|---|---|
| Registro | ¿`_meta.fuente_sql` existe en disco, mapea 1 a 1 con `_meta.consultas` vía `-- @data-key:` y detecta huérfanos en `SQL/phase_2_core/`? | [`check_registry.py`](check_registry.py) |
| Esquema | ¿Las columnas/alias del `SELECT` en cada query coinciden con las claves reales del JSON? | [`check_schema_contract.py`](check_schema_contract.py) |
| Invariantes cruzados | ¿Se cumplen cotas y totales entre consultas (`q3_federaciones`, particiones, `q5_temporal`, `_meta.total_filas`)? | [`check_cross_query.py`](check_cross_query.py) |

> `_meta.total_filas` no es el total de filas crudas de BigQuery, sino la suma de filas agregadas de las 11 claves exportadas a `data.json`. El check correspondiente valida esa semántica, no la que el nombre sugiere.

## Hallazgos del reconocimiento del repo

- `SQL/phase_1_cleaning/` no existe en el repositorio; `SQL/phase_2_core/` contiene un único archivo monolítico ([`QueryCapa01.sql`](../../SQL/phase_2_core/QueryCapa01.sql)) con **16** `SELECT`: **11** marcados con `-- @data-key:` (mapeo 1 a 1 con `_meta.consultas`) y **5** consultas exploratorias sin exportar (`Q6b`, `Q7a`, `Q8a`, `Q9a`, `Q10b`, reportadas como `[WARN]`).
- `_meta.fuente_sql` es un string (`"SQL/phase_2_core/QueryCapa01.sql"`), no una lista de archivos.
- En `q4a_eventos`, la columna real es `Event` (no `evento`).
- `_meta.total_filas` (`203`) representa `sum(_meta.consultas.values())` (filas agregadas en `data.json`), no las filas crudas de BigQuery (`q1_volumen.participaciones_totales = 11514`).

## Cómo correrlo

Desde la raíz del repositorio:

```bash
python labs/pipeline-integrity/check_registry.py
python labs/pipeline-integrity/check_schema_contract.py
python labs/pipeline-integrity/check_cross_query.py
```

Para probar detección negativa sobre el fixture roto (por `--data-path` o con la variable de entorno `DATA_PATH`):

```bash
python labs/pipeline-integrity/check_registry.py --data-path labs/pipeline-integrity/fixtures/data_sample.json
python labs/pipeline-integrity/check_schema_contract.py --data-path labs/pipeline-integrity/fixtures/data_sample.json
python labs/pipeline-integrity/check_cross_query.py --data-path labs/pipeline-integrity/fixtures/data_sample.json
```

Suite automatizada con `pytest`:

```bash
pytest tests/test_pipeline_integrity.py -v
```

## Deuda conocida

- **5 sentencias `SELECT` sin `@data-key`:** son `Q6b`, `Q7a`, `Q8a`, `Q9a` y `Q10b` (consultas exploratorias documentadas en [`QueryCapa01_guia.md`](../../SQL/phase_2_core/QueryCapa01_guia.md)). No son huérfanas: están documentadas y no se exportan a `data.json`.
  - `TODO`: si en el futuro se quiere formalizar, proponer marcador `-- @no-export: <razón>` y que `check_registry.py` lo reconozca.
- **`q5_temporal` sin año de cobertura declarado:** `q5_temporal` cubre 1964–2025, pero ni `_meta` ni `README.md` declaran el rango esperado. Hoy `check_cross_query.py` lo emite como `[WARN]`.
  - `TODO`: si se agrega `_meta.cobertura_anual: [1964, 2025]` al pipeline, el check puede pasar de `[WARN]` a `[FAIL]` cuando la cobertura se rompa. Eso requiere tocar `scripts/refresh_data.py`, fuera de scope de esta pieza.

## Qué NO verifica este lab

Queda explícitamente fuera de alcance el tramo remoto **CSV → Google Cloud Storage → BigQuery**, ya que requiere credenciales de servicio de Google Cloud (`GOOGLE_APPLICATION_CREDENTIALS`) y no es reproducible offline en local ni en CI estándar.

---

Artículo completo de la serie: [Integridad del pipeline: cuando el SQL y el JSON dejan de coincidir](../../docs/qa-series/04-integridad-pipeline.md).

