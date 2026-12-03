> Un dashboard puede mostrar gráficos impecables y, aun así, estar contando una historia equivocada.
>
> En una plataforma de análisis deportivo, un error en la captura, transformación o procesamiento de los datos puede propagarse hasta los indicadores que utiliza un entrenador para tomar decisiones.
>
> En mi nuevo artículo exploro cómo aplicar **Quality Assurance a todo el ciclo de datos deportivos**, desde el registro de una sesión hasta la visualización de resultados.
>
> Porque antes de confiar en un indicador, tenemos que confiar en los datos que lo construyeron.

# QA en el ciclo de datos deportivos: ¿qué pasa cuando un dato incorrecto llega al análisis?

Una plataforma de análisis deportivo puede mostrar gráficos, tendencias e indicadores perfectamente presentados y, aun así, estar trabajando con información incorrecta.

En el análisis del rendimiento, los datos atraviesan distintas etapas antes de convertirse en información útil para un entrenador o preparador físico.

Se registran, procesan, transforman, almacenan y finalmente se utilizan para construir indicadores que ayudan a interpretar el estado de un deportista.

Pero ¿qué sucede si un error aparece en alguna de esas etapas y llega hasta el resultado final?

## Imaginemos un ciclo de monitoreo de carga

Un deportista completa una sesión de entrenamiento. Al finalizar, registra su percepción subjetiva del esfuerzo (RPE), mientras que el sistema recupera la duración de la sesión.

Con esos dos valores podemos calcular la carga de sesión mediante el método session-RPE:

**Carga de sesión = RPE × duración en minutos**

Supongamos los siguientes registros:

| Sesión | RPE | Duración | Carga |
|---|---:|---:|---:|
| Lunes | 6 | 60 min | 360 UA |
| Martes | 7 | 75 min | 525 UA |
| Jueves | 5 | 60 min | 300 UA |

La operación parece sencilla. Sin embargo, antes de confiar en el resultado necesitamos preguntarnos:

- ¿El RPE corresponde al deportista correcto?
- ¿La duración representa el tiempo efectivo de la sesión?
- ¿El registro fue asociado a la fecha correcta?
- ¿Se duplicó alguna sesión durante la sincronización?
- ¿Qué ocurre cuando falta uno de los dos valores?

Un error en cualquiera de estos puntos puede propagarse hacia los indicadores posteriores.

## ¿Dónde entra QA?

Podemos dividir el ciclo en cinco etapas y definir controles específicos para cada una.

**1. Captura de datos**

El sistema recibe información desde formularios, dispositivos o integraciones externas.

Desde QA validaría:

- Campos obligatorios.
- Tipos de datos y rangos permitidos.
- Identificación correcta del deportista.
- Fechas y zonas horarias.
- Registros duplicados.

Por ejemplo, un RPE de 75 debería ser rechazado si el protocolo utiliza una escala de 0 a 10.

**2. Transformación y procesamiento**

Los datos originales se convierten en variables utilizables para el análisis.

Acá probaría:

- Fórmulas y unidades de medida.
- Conversiones entre formatos.
- Redondeos.
- Tratamiento de valores nulos.
- Reglas de normalización.

También verificaría que una sesión incompleta no termine generando una carga aparentemente válida.

**3. Almacenamiento e integridad**

Los registros se guardan y relacionan con otros datos del deportista.

Algunos controles importantes:

- Integridad de las relaciones entre deportistas y sesiones.
- Ausencia de duplicados.
- Consistencia entre datos originales y procesados.
- Correcta actualización de registros modificados.

**4. Cálculo de indicadores**

Los datos procesados se utilizan para construir métricas y tendencias.

Por ejemplo, si calculamos la carga semanal, necesitamos comprobar que:

- Se incluyan las sesiones correspondientes al período.
- No se contabilicen dos veces los mismos registros.
- Las semanas de descanso se interpreten correctamente.
- Los períodos incompletos no se confundan con semanas de carga cero.

**5. Visualización y consumo**

Finalmente, los resultados llegan a un dashboard o informe.

Desde QA comprobaría que los indicadores mostrados coincidan con los datos procesados, que los filtros funcionen correctamente y que la visualización no oculte información faltante.

Un gráfico puede estar perfectamente renderizado y representar una realidad equivocada.

## El concepto más importante: trazabilidad

Una de las cosas que considero fundamentales es poder reconstruir el recorrido de cada indicador.

Si un entrenador observa una variación inesperada en la carga semanal, deberíamos poder responder:

- ¿Qué sesiones participaron del cálculo?
- ¿De dónde provino cada dato?
- ¿Qué transformaciones se aplicaron?
- ¿Qué registros fueron excluidos?
- ¿Qué versión de la fórmula se utilizó?

Sin trazabilidad, detectar el origen de un error puede convertirse en una investigación mucho más compleja.

## Una mirada desde QA

Cuando testeamos una plataforma de análisis deportivo, no alcanza con comprobar que los formularios funcionan o que los gráficos se muestran correctamente.

Tenemos que validar el ciclo completo: desde la captura del dato hasta el indicador que finalmente utiliza el cuerpo técnico.

**La calidad del análisis depende de la calidad de todo el recorrido de los datos.**

Y desde QA tenemos una responsabilidad importante: asegurarnos de que cada transformación preserve la integridad de la información y que los resultados puedan ser explicados, reproducidos y verificados.

Porque un dashboard no convierte automáticamente datos en información confiable.

Primero tenemos que asegurarnos de que esos datos merezcan nuestra confianza.

---

## Índice de la serie

1. Validación de captura *(próximamente)*
2. Testing de cálculos *(próximamente)*
3. Testing temporal *(próximamente)*
4. [Integridad del pipeline](04-integridad-pipeline.md) ← ya publicada
5. [Testing del dashboard](05-testing-dashboard.md) ← ya publicada
