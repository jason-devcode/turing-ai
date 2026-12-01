# ADR 0023 — Volver a los tests escritos por el LLM como estrategia por defecto

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H017](../historias/H017-volver-a-tests-del-llm.md). Sustituye como estrategia por defecto a los ADRs [0019](0019-tests-desde-los-ejemplos-del-plan.md), [0021](0021-ejemplos-por-funcion.md) y [0022](0022-exigir-formulas.md). El [ADR 0020](0020-ejemplos-como-formulas.md) queda disponible en las herramientas, pero no se usa en la red.

## Contexto

Resultados con `qwen2.5:3b` (plan) + `qwen2.5-coder:3b` (código), una ejecución por estrategia:

| Estrategia | Tests en verde |
|---|---|
| Tests del LLM + contrato `devuelve` (H012) | 23/28 (82 %) |
| Tests del LLM + catálogo (H013) | 12/21 (57 %) |
| Tests desde los ejemplos del plan (H014) | 7/20 (35 %) |
| Ejemplos por función con fórmula recomendada (H015) | 11/18 (61 %) |
| Fórmulas obligatorias (H016) | 8/20 (40 %) |

Con los ejemplos como única verdad, el modelo general de 3B resultó ser el eslabón débil: primero en la aritmética y, una vez resuelta, en la semántica. Sus tests bloqueaban implementaciones que eran correctas.

## Decisión

1. Los tests vuelven a escribirlos el **modelo de código** (`escribir_test`), guiado por la firma, la descripción, el contrato `devuelve`, los ejemplos orientativos del plan y las reglas de negocio.
2. El plan vuelve a incluir de 1 a 3 ejemplos por función como **orientación**: texto libre, sin validar ni convertir en tests.
3. La corrección puede modificar tanto los tests como la implementación (ADR 0010/0012).
4. Se mantienen todas las mejoras posteriores que no dependen de los ejemplos como verdad (ADRs 0014–0018, robustez y normalizaciones).
5. Las herramientas `validar_ejemplos` y `tests_desde_ejemplos` se conservan, con sus tests, para poder comparar estrategias más adelante con el plan fijo.

## Alternativas consideradas

- **Medir con el plan fijo antes de decidir:** sigue siendo recomendable (una ejecución por estrategia tiene mucho ruido), pero el usuario prefiere volver ahora a la estrategia con mejor resultado observado.
- **Verificar los ejemplos con un segundo modelo (consenso):** más llamadas y sin garantía de mejorar la semántica con modelos de 3B.

## Consecuencias

- Vuelve a haber dos fuentes de verdad (tests e implementación) que pueden contradecirse; el ciclo de corrección y el contrato `devuelve` son los que las acercan.
- La comparación entre estrategias sigue teniendo ruido por la variabilidad del plan.
