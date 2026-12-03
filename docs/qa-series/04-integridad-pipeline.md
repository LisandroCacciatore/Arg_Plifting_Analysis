# Integridad del pipeline: cuando el SQL y el JSON dejan de coincidir

*Pieza 4 de la serie [QA en el ciclo de datos deportivos](00-intro-qa-ciclo-datos.md).*

## 1. El problema

En una versión previa del repositorio, `assets/data/data.json` podía contener claves o campos que ninguna consulta documentada producía (como `Place` en lugar de `tipo_resultado`), o convivir con queries no exportadas y cambios silenciosos de esquema entre el SQL y el JSON final. El dashboard leía un archivo aparentemente válido pero sin trazabilidad verificable hasta su consulta de origen.

## 2. Por qué importa

Sin un registro verificable entre las queries SQL y `data.json`, la trazabilidad se rompe. Si alguien pregunta *"¿de dónde sale este número?"*, la respuesta tiene que ser exacta: *"de esta consulta con este `@data-key`, en esta versión del repositorio, con estas columnas y estas cotas entre consultas"*. De lo contrario, el pipeline puede publicar datos huérfanos o con drift de esquema sin disparar errores.

## 3. Cómo se testea

El laboratorio [`labs/pipeline-integrity/`](../../labs/pipeline-integrity/README.md) valida el tramo **local** del pipeline (`SQL/phase_2_core/*.sql` → `assets/data/data.json`) en tres capas independientes (sin importar lógica de `scripts/refresh_data.py`):

1. **Registro ([`check_registry.py`](../../labs/pipeline-integrity/check_registry.py)):** verifica que `_meta.fuente_sql` exista en disco (`SQL/phase_2_core/QueryCapa01.sql`), que las 11 claves de `_meta.consultas` mapeen 1 a 1 con los marcadores `-- @data-key:` del SQL, y detecta archivos o sentencias `SELECT` huérfanas (`[WARN]` para las 5 queries exploratorias sin `@data-key`).
2. **Esquema ([`check_schema_contract.py`](../../labs/pipeline-integrity/check_schema_contract.py)):** extrae las columnas/alias de la cláusula `SELECT ... FROM` de cada query marcada y las compara en ambos sentidos contra las claves de `payload[key]` (detecta columnas faltantes por serialización y columnas extra por drift).
3. **Invariantes cruzados ([`check_cross_query.py`](../../labs/pipeline-integrity/check_cross_query.py)):** verifica relaciones entre consultas sin duplicar los checks de la pieza 05 (`sum(q3_federaciones) <= q1_volumen.participaciones_totales`, consistencia entre particiones del universo, `_meta.total_filas == sum(_meta.consultas.values())`, y `[WARN]` donde no hay catálogo cerrado declarado en `_meta`/`README.md`). Aclaración: `_meta.total_filas` no es el total de filas crudas de BigQuery (`11514`), sino la suma de filas agregadas de las 11 claves exportadas a `data.json` (`203`), y el check valida esa semántica.

Extracto de [`check_registry.py`](../../labs/pipeline-integrity/check_registry.py):

```python
sin_sql = sorted(consultas_keys - sql_keys_set)
sin_meta = sorted(sql_keys_set - consultas_keys)
sin_payload = sorted(k for k in consultas_keys if k not in payload)
```

Extracto de [`check_schema_contract.py`](../../labs/pipeline-integrity/check_schema_contract.py):

```python
faltan_en_json = sorted(sql_set - json_set)
sobran_en_json = sorted(json_set - sql_set)
if faltan_en_json or sobran_en_json:
    _fail(f"{key}: ...")
```

Extracto de [`check_cross_query.py`](../../labs/pipeline-integrity/check_cross_query.py):

```python
if actual != esperado:
    _fail(f"_meta.total_filas={actual} != sum(_meta.consultas.values())={esperado}")
    return False
```

### Qué NO verifica este lab

Este laboratorio **no** verifica el tramo remoto **CSV → Google Cloud Storage → BigQuery**. Ejecutar queries contra BigQuery o listar buckets requiere credenciales de servicio (`GOOGLE_APPLICATION_CREDENTIALS`), por lo que no es reproducible offline en local ni en runners sin secretos de CI. Acotar el alcance al tramo versionado del repositorio es una decisión deliberada de diseño: que el control sea determinista y ejecutable por cualquier revisor.

## 4. Qué queda demostrado

El vínculo entre el SQL fuente y `assets/data/data.json` queda verificado sin tocar BigQuery:

- Si desaparece un archivo SQL declarado o se agrega una clave fantasma en `_meta.consultas`, [`check_registry.py`](../../labs/pipeline-integrity/check_registry.py) falla con `[FAIL]`.
- Si una query y el JSON divergen en nombres de columnas (por ejemplo `Event` vs `evento`), [`check_schema_contract.py`](../../labs/pipeline-integrity/check_schema_contract.py) detecta el drift.
- Si una consulta supera el total bruto de `q1_volumen` o se altera `_meta.total_filas`, [`check_cross_query.py`](../../labs/pipeline-integrity/check_cross_query.py) lo rechaza.

El fixture [`labs/pipeline-integrity/fixtures/data_sample.json`](../../labs/pipeline-integrity/fixtures/data_sample.json) y la suite [`tests/test_pipeline_integrity.py`](../../tests/test_pipeline_integrity.py) demuestran tanto la pasada en verde sobre los datos reales como el rechazo ante fallas inyectadas.

## 5. Reproducirlo

Desde la raíz del repositorio:

```bash
python labs/pipeline-integrity/check_registry.py
python labs/pipeline-integrity/check_schema_contract.py
python labs/pipeline-integrity/check_cross_query.py
```

Para correr la suite automatizada (casos reales y negativos):

```bash
pytest tests/test_pipeline_integrity.py -v
```
