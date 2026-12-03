# Dashboard Contract Lab — Testing del dashboard

## Problema

En una versión previa del proyecto, el dashboard de powerlifting mostraba valores de ejemplo como si fueran datos reales de producción. Los gráficos se dibujaban sin errores visibles y las verificaciones basadas solo en texto del DOM no detectaban la discrepancia. Este laboratorio valida que el artefacto `data.json` provenga del pipeline real y mantenga coherencia matemática interna.

## Qué valida

| Capa | Pregunta que responde | Check |
|---|---|---|
| Procedencia | ¿`data.json` es un artefacto real, fresco y generado por `scripts/refresh_data.py`? | [`check_provenance.py`](check_provenance.py) |
| Consistencia | ¿Los totales, porcentajes y ordenamientos coinciden con un recálculo independiente? | [`check_consistency.py`](check_consistency.py) |

## Cómo correrlo

Desde la raíz del repositorio:

```bash
python labs/dashboard-contract/check_provenance.py
python labs/dashboard-contract/check_consistency.py
python labs/dashboard-contract/check_consistency.py --data-path labs/dashboard-contract/fixtures/data_sample.json
```

También podés apuntar los scripts a otro archivo con la variable de entorno
`DATA_PATH` (usada por los tests para el fixture) o con `--data-path`.

También podés correr la suite automatizada con `pytest`:

```bash
pytest tests/test_dashboard_contract.py -v
```

## Qué demuestra

- Los datos reales (`assets/data/data.json`) deben superar las validaciones de procedencia y consistencia.
- El fixture alterado [`fixtures/data_sample.json`](fixtures/data_sample.json) debe ser **rechazado** (`[FAIL]` y código de salida distinto de `0`) tanto en procedencia (`_meta.generado_por = "sample"`) como en consistencia (desajuste en `q2_sexo` y desorden en `q3_federaciones`).

---

Artículo completo de la serie: [Testing del dashboard: cuando el gráfico está bien y el dato está mal](../../docs/qa-series/05-testing-dashboard.md).
