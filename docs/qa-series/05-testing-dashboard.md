# Testing del dashboard: cuando el gráfico está bien y el dato está mal

*Pieza 5 de la serie [QA en el ciclo de datos deportivos](00-intro-qa-ciclo-datos.md).*

## 1. El problema

Un dashboard sobre análisis descriptivo de powerlifting argentino (OpenPowerlifting) mostraba gráficos e indicadores coherentes entre sí. El problema no era el cálculo ni el diseño visual: en una versión previa, el sitio terminaba mostrando datos de ejemplo como si fueran resultados reales de producción, y nadie lo detectaba porque las verificaciones miraban la presencia de elementos en el DOM o el estado del `fetch`, sin validar la procedencia real ni la consistencia de lo que se graficaba.

## 2. Por qué importa

Cuando un dashboard falla con un error visible o un gráfico vacío, alguien investiga. En cambio, un dashboard internamente consistente construido sobre datos que nunca ocurrieron es mucho más peligroso: nadie lo cuestiona, y quienes toman decisiones interpretan números ficticios como si describieran competencias y atletas reales.

Además, si el frontend o el pipeline de generación se limitan a verificar que las claves existan (`q1_volumen`, `q2_sexo`, `q3_federaciones`, `q4a_eventos`, `q5_temporal`), un fixture o archivo desactualizado puede pasar los controles estructurales sin levantar alertas.

## 3. Cómo se testea

El laboratorio [`labs/dashboard-contract/`](../../labs/dashboard-contract/README.md) separa la verificación en dos capas independientes:

1. **Procedencia ([`check_provenance.py`](../../labs/dashboard-contract/check_provenance.py)):** comprueba que `assets/data/data.json` sea un artefacto de producción real, fresco y generado por `scripts/refresh_data.py`.
2. **Consistencia ([`check_consistency.py`](../../labs/dashboard-contract/check_consistency.py)):** recalcula totales, porcentajes y ordenamientos desde cero —sin importar nada de `scripts/refresh_data.py` para evitar tests tautológicos— y los compara contra `data.json`.

### Capa 1: Procedencia

Verifica en orden: existencia del archivo, ausencia de marcadores de ejemplo (`sample`, `demo`, `example`, `fixture`, `mock`, `test`, `lorem`, `dummy`, `placeholder`) en `_meta.generado_por`, presencia de las claves mínimas (`generado_por`, `ultima_actualizacion`, `fuente_sql`, `consultas`), antigüedad menor a `MAX_AGE_DAYS = 30` días, coincidencia exacta con `"scripts/refresh_data.py"`, conteo de filas por clave contra `_meta.consultas` y verificación de `_meta.content_hash` (o `[WARN]` si no está presente).

Extracto de [`check_provenance.py`](../../labs/dashboard-contract/check_provenance.py):

```python
MAX_AGE_DAYS = 30
EXPECTED_GENERATOR = "scripts/refresh_data.py"
SAMPLE_MARKERS = (
    "sample", "demo", "example", "fixture", "mock",
    "test", "lorem", "dummy", "placeholder",
)

# 4. _meta.ultima_actualizacion parseable y menor a MAX_AGE_DAYS días.
age_days = (today - parsed_date).days
if age_days >= MAX_AGE_DAYS:
    _fail(
        f"_meta.ultima_actualizacion ({parsed_date.isoformat()}) tiene "
        f"{age_days} días de antigüedad (límite: < {MAX_AGE_DAYS} días)"
    )
    passed = False

# 5. _meta.generado_por == "scripts/refresh_data.py".
if generador != EXPECTED_GENERATOR:
    _fail(
        f"_meta.generado_por debe ser {EXPECTED_GENERATOR!r}, "
        f"se encontró {generador!r}"
    )
    passed = False
```

### Capa 2: Consistencia (oráculo independiente)

Recalcula indicadores clave desde los datos crudos del JSON:

- **`check_sexo`**: valida que `sum(q2_sexo[*].participaciones) == q1_volumen.participaciones_totales` y que cada porcentaje coincida con `participaciones / total * 100` (`TOLERANCE_PCT = 0.05`).
- **`check_federaciones`**: valida los porcentajes de `q3_federaciones` contra el total y exige orden descendente por `participaciones`.
- **`check_eventos`**: valida que `sum(q4a_eventos[*].porcentaje)` sea `100 ± 0.1`.
- **`check_temporal`**: valida que `q5_temporal[*].anio` tenga años únicos y ordenados ascendentemente.

Extracto de [`check_consistency.py`](../../labs/dashboard-contract/check_consistency.py):

```python
TOLERANCE_PCT = 0.05
TOLERANCE_SUM_PCT = 0.1

def check_sexo(payload: dict[str, Any]) -> bool:
    total = payload["q1_volumen"]["participaciones_totales"]
    suma_sexo = sum(row["participaciones"] for row in payload["q2_sexo"])
    if suma_sexo != total:
        _fail(
            f"check_sexo: suma(q2_sexo.participaciones)={suma_sexo} != "
            f"q1_volumen.participaciones_totales={total}"
        )
        return False
    ...
```

## 4. Qué queda demostrado

Un pipeline en CI ya no puede dar por válido un fixture disfrazado de artefacto de producción. La suite [`tests/test_dashboard_contract.py`](../../tests/test_dashboard_contract.py) ejecuta ambos scripts contra el `data.json` real y también como **test negativo** contra [`fixtures/data_sample.json`](../../labs/dashboard-contract/fixtures/data_sample.json):

- `check_provenance.py` rechaza `data_sample.json` porque `_meta.generado_por` es `"sample"`.
- `check_consistency.py` rechaza `data_sample.json` porque la suma de `q2_sexo` no coincide con `q1_volumen.participaciones_totales` y `q3_federaciones` está desordenada.

Si el dashboard vuelve a recibir datos de ejemplo o alterados, el check falla de forma explícita (`[FAIL]` y código de salida `1`).

## 5. Reproducirlo

Desde la raíz del repositorio:

```bash
python labs/dashboard-contract/check_provenance.py
python labs/dashboard-contract/check_consistency.py
python labs/dashboard-contract/check_consistency.py --data-path labs/dashboard-contract/fixtures/data_sample.json
```

Para ejecutar los tests automatizados (positivos y negativos):

```bash
pytest tests/test_dashboard_contract.py -v
```
