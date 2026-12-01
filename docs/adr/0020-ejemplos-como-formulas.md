# ADR 0020 — Resultados de los ejemplos como fórmulas: el LLM formula, el motor calcula

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H015](../historias/H015-ejemplos-como-formulas.md). Amplía el [ADR 0019](0019-tests-desde-los-ejemplos-del-plan.md) y es una aplicación directa del [ADR 0002](0002-el-llm-propone-el-motor-decide.md).

## Contexto

Con los tests generados desde los ejemplos del plan (ADR 0019), la ejecución de H014 bajó al 35 % de tests en verde. El modelo general de 3B escribía bien la lógica, pero calculaba mal los resultados: `calcular_iva(100.0, 5.0) -> 21.0` en lugar de 19.95. Como esos tests no se pueden modificar, los errores aritméticos del plan bloqueaban a implementaciones que eran correctas.

## Decisión

1. **El resultado de un ejemplo puede ser una fórmula.** `parse_ejemplo` prueba en este orden: excepción integrada, valor literal y fórmula.
2. **La fórmula se evalúa con `braincontext.expr`** (el mismo evaluador seguro de las reglas), con una pizarra de facts vacía: solo números, textos, operadores aritméticos y de comparación, `and`, `or`, `not`, `x if c else y` y las funciones permitidas (`round`, `min`, `max`, `abs`, `sum`, …). Un nombre suelto (una variable) da un error concreto: "la fórmula solo puede usar números".
3. **Trazabilidad:** el caso guarda la fórmula y su valor (`{"llamada": …, "esperado": 19.95, "formula": "(100.0 - 5.0) * 0.21"}`), y el test generado lleva la fórmula como comentario.
4. **Tolerancia:** si el valor viene de una fórmula y es decimal, se compara con `assertAlmostEqual(…, places=2)`, porque las implementaciones redondean importes y la fórmula no. Los literales decimales mantienen `places=6`.
5. Las instrucciones del plan piden fórmulas para los resultados numéricos.

## Alternativas consideradas

- **Que el LLM revise sus propias cuentas:** sigue dependiendo de su aritmética.
- **Votación entre varias respuestas del plan:** más llamadas, y un error sistemático se repite en todas.
- **Calcular el resultado ejecutando la implementación:** convertiría a la implementación en su propio oráculo.

## Consecuencias

- Los errores aritméticos desaparecen; los errores de **razonamiento** (una fórmula que no refleja la regla de negocio) siguen siendo posibles, pero son visibles en el comentario del test.
- Comparar con 2 decimales puede ocultar diferencias menores de un céntimo; es aceptable para importes y se puede ajustar por dominio si hace falta.
