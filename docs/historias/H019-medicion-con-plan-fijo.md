# H019 — Medir las estrategias con el plan fijo y varias repeticiones

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H018](H018-nombres-normalizados-en-el-codigo.md)

## Dictado

> Sí, medídelo

Es la respuesta a esta propuesta, hecha tras comprobar que la misma estrategia dio un 92 % (H017) y un 38 % (H018):

> Montar una medición con el plan fijo: generar el plan una vez y reutilizarlo; ejecutar cada estrategia N veces (por ejemplo 3–5) sobre ese mismo plan; comparar medias y dispersión.

## Interpretación

Las comparaciones de H013 a H018 eran de una sola ejecución, y cada una con un plan distinto (de 5 a 11 funciones). Así no se puede saber si una mejora ayuda o si simplemente tocó un plan más fácil. Para comparar estrategias de tests de forma justa ([ADR 0024](../adr/0024-medicion-con-plan-fijo.md)):

1. **Plan fijo.** Se genera una vez (o se carga de un fichero) y todas las ejecuciones parten de él. La red admite una entrada alternativa, `desde_plan`, que recibe el plan como fact y ejecuta solo las fases siguientes.
2. **Estrategias seleccionables por fact.** `estrategia.tests` elige cómo se escriben los tests: `llm` (por defecto, ADR 0023) o `ejemplos` (ejemplos con fórmula por función, ADRs 0020–0022). Así se pueden comparar en igualdad de condiciones sin mantener dos dominios.
3. **Repeticiones con semillas distintas.** Cada repetición usa otra semilla del LLM, para medir la variabilidad real de los modelos y no repetir siempre la misma respuesta.
4. **Resultados:** por estrategia, la media, el mínimo y el máximo del porcentaje de tests en verde, más el tiempo, las llamadas al LLM y las funciones con tests. Cada ejecución se guarda en JSON y se genera una tabla en Markdown.
5. **Logs en la consola** ([preferencia del usuario](H017-volver-a-tests-del-llm.md)): una línea por fase de cada ejecución, y la traza completa con `--trace`.

**Suposición:** 2 estrategias × 3 repeticiones, unos 10–15 minutos con los modelos de 3B.

## Historias de usuario

### H019.1 — Ejecutar a partir de un plan dado

Como **usuario**, quiero ejecutar la construcción a partir de un plan ya generado, para que todas las comparaciones partan del mismo diseño.

- [x] Célula de entrada `desde_plan` y la CLI `--entry desde_plan` con el fact `plan`.

### H019.2 — Estrategia de tests elegible

Como **usuario**, quiero elegir la estrategia de tests con un fact, para comparar estrategias sin cambiar el dominio.

- [x] `estrategia.tests`: `llm` (por defecto) o `ejemplos`.

### H019.3 — Script de medición

Como **usuario**, quiero un script que mida varias estrategias con varias repeticiones sobre el mismo plan y me dé una tabla con medias y dispersión.

- [x] `scripts/medir_estrategias.py` con `--plan`, `--estrategias`, `--repeticiones` y `--trace`.

### H019.4 — Medición real

- [x] `llm` frente a `ejemplos`, con 3 repeticiones cada una y `qwen2.5:3b` + `qwen2.5-coder:3b`.

#### Resultado (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, plan fijo de 7 funciones, 3 repeticiones)

| Estrategia | Tests en verde (media) | Mín. | Máx. | Tiempo medio | Atascos |
|---|---|---|---|---|---|
| `llm` | **42.9 %** | 38.1 % | 52.4 % | 118 s | 4 |
| `ejemplos` | 22.1 % | 20.0 % | 26.3 % | 125 s | 8 |

Conclusiones:

1. **`llm` es mejor que `ejemplos` con el mismo plan** en las tres repeticiones. Confirma la decisión del [ADR 0023](../adr/0023-volver-a-tests-del-llm.md).
2. **El 92 % de H017 fue sobre todo un plan fácil**: con este plan, `llm` se queda entre el 38 % y el 52 %.
3. **Fallos del propio plan**, comunes a todas las ejecuciones: `calcular_precio_final(subtotal, descuento, impuestos)` no recibe los cupones, pero su implementación intenta usarlos (`NameError: cupones` en las 3 repeticiones de `llm`), y el descuento por volumen se define sobre el subtotal cuando el contexto habla de unidades. Ninguna estrategia de tests arregla un plan mal diseñado.
4. **Imports circulares** creados por los imports automáticos ([ADR 0018](../adr/0018-catalogo-de-funciones-e-imports-automaticos.md)): en 2 repeticiones de `ejemplos`, dos módulos se importan mutuamente y fallan dos ficheros de test enteros.
5. **Métrica engañosa**: cuando un fichero de tests no se puede importar, sus tests no cuentan en el total (1/5 en lugar de 1/19), lo que infla el porcentaje.

## Trazabilidad

- [ADR 0024](../adr/0024-medicion-con-plan-fijo.md), [ADR 0023](../adr/0023-volver-a-tests-del-llm.md).
