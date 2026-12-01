# ADR 0024 — Medición de estrategias con plan fijo, estrategia por fact y semillas por repetición

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H019](../historias/H019-medicion-con-plan-fijo.md). Complementa el [ADR 0023](0023-volver-a-tests-del-llm.md).

## Contexto

La misma estrategia dio un 92 % en una ejecución y un 38 % en la siguiente, porque el plan generado cambiaba (de 5 a 11 funciones, con módulos distintos). Las decisiones de H013 a H018 se basaron en una sola ejecución cada una, con ese ruido.

## Decisión

1. **Entrada `desde_plan`.** Una célula de entrada alternativa recibe el plan validado como fact (`plan`) y dispara las mismas fases que `inicio` salvo la de planificación. El plan se obtiene una vez (con `--entry fase_plan` o de un fichero JSON) y se reutiliza.
2. **Estrategia de tests por fact.** `estrategia.tests` (por defecto `llm`) decide en `test_funcion` qué sub-red escribe los tests:
   - `llm`: `test_llm` → `escribir_test` (ADR 0023);
   - `ejemplos`: `tests_por_ejemplos` → `escribir_ejemplos` → `generar_tests` (ADRs 0020–0022), con `test_llm` como alternativa.
3. **Semillas por repetición.** El script de medición crea los clientes del LLM con `seed = semilla_base + repetición`. Con la misma semilla y `temperature=0` las repeticiones serían (casi) idénticas y no medirían la variabilidad.
4. **`scripts/medir_estrategias.py`** ejecuta estrategias × repeticiones sobre el mismo plan, guarda cada resultado en JSON y escribe una tabla Markdown con la media, el mínimo y el máximo del porcentaje de tests en verde y el resto de métricas. Muestra el progreso en la consola.

## Alternativas consideradas

- **Fijar el plan con la caché del LLM:** también fijaría las respuestas posteriores con las mismas entradas y ocultaría la variabilidad.
- **Mantener un dominio por estrategia:** duplicaría las células comunes, que tenderían a divergir.

## Consecuencias

- Las comparaciones futuras deben hacerse con este script y no con ejecuciones sueltas.
- La red vuelve a contener las células de la estrategia de ejemplos, inactivas por defecto.
