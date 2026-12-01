# ADR 0021 — Ejemplos en una célula propia por función

- **Estado:** Sustituido por [0023](0023-volver-a-tests-del-llm.md) como estrategia por defecto
- **Fecha:** 2026-12-01
- **Relacionado con:** [H015](../historias/H015-ejemplos-como-formulas.md). Modifica el [ADR 0019](0019-tests-desde-los-ejemplos-del-plan.md) (los ejemplos ya no vienen en el plan) y mantiene el [ADR 0020](0020-ejemplos-como-formulas.md) (fórmulas calculadas por el motor).

## Contexto

Con los ejemplos dentro del plan, el prompt de planificación pedía a la vez módulos, firmas, contratos, ejemplos con fórmula y reglas de negocio. En la primera ejecución de H015, el modelo general de 3B ignoró la instrucción de las fórmulas en los tres intentos y produjo errores mecánicos (ids y módulos duplicados, ejemplos truncados). Bastaba un fallo en una función para rechazar el plan entero.

## Decisión

1. **El plan solo diseña:** paquete, módulos, funciones (nombre, firma, descripción y `devuelve`) y reglas de negocio. Ya no incluye ejemplos.
2. **Ejemplos por función, en la fase de tests.** Para cada función del plan:
   - `escribir_ejemplos` (rol `lenguaje`) recibe solo la firma, la descripción, el contrato `devuelve`, las reglas del plan y el contexto, y devuelve de 1 a 3 ejemplos con el resultado numérico como fórmula;
   - `validar_ejemplos` los analiza con `parse_ejemplo` (ADR 0019/0020), calcula las fórmulas y devuelve `casos`. Si ninguno es válido, devuelve los errores concretos;
   - un `loop` (máx. 3 intentos, con detección de atasco) reintenta **solo esa función**;
   - con casos válidos, `tests_desde_ejemplos` genera los tests sin LLM. Sin casos válidos, se recurre a `test_llm`.
3. **Normalizaciones del plan** (ADR 0014): los módulos con el mismo nombre se fusionan; los ids de reglas repetidos se eliminan; un id de regla igual al nombre de una función se renombra a `regla_<id>`.

## Alternativas consideradas

- **Mantener los ejemplos en el plan y endurecer las instrucciones:** el modelo ya las ignoraba; más texto empeora el problema.
- **Un solo paso de ejemplos para todas las funciones:** vuelve a ser una tarea grande, y un error afectaría a todas.

## Consecuencias

- Una llamada más al modelo general por función, pero cada una es pequeña y se reintenta de forma aislada.
- El plan es más corto y más fácil de validar, así que es más probable que salga válido al primer intento.
- Los stubs ya no llevan los ejemplos en su docstring (se crean antes). La implementación los ve en los tests generados, con la fórmula como comentario.
