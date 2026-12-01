# H017 — Volver a los tests escritos por el LLM (estrategia de H012)

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H014](H014-tests-desde-los-ejemplos-del-plan.md), [H015](H015-ejemplos-como-formulas.md) y [H016](H016-exigir-formulas.md)

## Dictado

> Volver a H012

Es la elección entre estas dos opciones, planteadas tras H016:

1. Medir las estrategias con el plan fijo (caché) y varias ejecuciones de cada una.
2. **Volver a la estrategia de H012** (tests escritos por el LLM), manteniendo las mejoras de robustez, el catálogo y las normalizaciones posteriores.

## Interpretación

Con un modelo general de 3B, sus ejemplos no son fiables como única fuente de verdad: primero fallaba la aritmética y, una vez resuelta con fórmulas, la semántica. Los tests escritos por el modelo de código, guiados por el contrato `devuelve` (H012), dieron el mejor resultado observado (82 %).

Se restaura el flujo de H012 y se conserva todo lo construido después que no depende de los ejemplos como verdad ([ADR 0023](../adr/0023-volver-a-tests-del-llm.md)):

- **Se restaura:**
  - el plan vuelve a incluir de 1 a 3 ejemplos por función, como **orientación** (texto libre `llamada -> resultado`, sin validar);
  - los stubs los muestran en el docstring;
  - `escribir_test` (modelo de código) escribe los tests a partir de la firma, la descripción, el contrato `devuelve`, los ejemplos y las reglas;
  - la corrección puede modificar tanto el test como la implementación.
- **Se mantiene:** el catálogo de funciones e imports automáticos (H013), la limpieza de imports, la normalización de `datos` y de decimales, las normalizaciones del plan (tildes, firmas, funciones y módulos duplicados, ids de reglas), la tolerancia a excepciones de herramientas, los grupos de corrección y la detección de atasco.
- **Se conserva sin usar en la red:** las herramientas `validar_ejemplos` y `tests_desde_ejemplos`, con sus tests, por si más adelante se comparan estrategias con el plan fijo.
- **Se retiran de la red:** las células `escribir_ejemplos`, `generar_tests` y `test_llm`.

## Historias de usuario

### H017.1 — Flujo de tests de H012

Como **usuario**, quiero que los tests los vuelva a escribir el modelo de código, guiado por el contrato y los ejemplos orientativos del plan, para recuperar la estrategia que mejor resultado dio.

- [x] El plan incluye ejemplos orientativos sin validar.
- [x] `test_funcion` vuelve a ser el bucle sobre `escribir_test`.
- [x] Se retiran de la red `escribir_ejemplos`, `generar_tests` y `test_llm`.

### H017.2 — Sin perder lo construido después

- [x] Los tests automáticos de robustez, catálogo y normalizaciones siguen pasando.

### H017.3 — Nueva ejecución real

- [x] Ejecución en la Terminal con `--trace` y comparación con H012–H016.

#### Resultado (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, sin caché)

| Estrategia | Tests en verde | Tiempo |
|---|---|---|
| H012 (tests del LLM + contrato) | 23/28 (82 %) | 133 s |
| H013 (+ catálogo) | 12/21 (57 %) | 130 s |
| H014 (ejemplos del plan) | 7/20 (35 %) | 115 s |
| H015 (ejemplos por función) | 11/18 (61 %) | 75 s |
| H016 (fórmulas obligatorias) | 8/20 (40 %) | 92 s |
| **H017 (H012 + todas las mejoras de robustez)** | **11/12 (92 %)** | **89 s** |

Plan válido al primer intento (5 funciones en 4 módulos), 0 errores del motor y red de negocio válida. Una función quedó sin tests (4 de 5), y el único test que falla (`95.0 != 80.5` en el precio con descuentos) lo detectó el detector de atasco tras 6 vueltas.

Es una sola ejecución, con un plan más pequeño que en otras (5 funciones frente a 6–11). La variabilidad del plan sigue siendo una fuente importante de ruido al comparar.

## Trazabilidad

- [ADR 0023](../adr/0023-volver-a-tests-del-llm.md); deja sin efecto, como estrategia por defecto, los ADRs [0019](../adr/0019-tests-desde-los-ejemplos-del-plan.md), [0021](../adr/0021-ejemplos-por-funcion.md) y [0022](../adr/0022-exigir-formulas.md).
