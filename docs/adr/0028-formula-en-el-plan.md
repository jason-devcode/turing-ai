# ADR 0028 — Fórmula en código en el plan cuando una función usa otras

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H021](../historias/H021-empezar-por-una-funcion.md) (peldaño 3). Complementa el contrato `devuelve` ([ADR 0017](0017-contrato-de-retorno-en-el-plan.md)).

## Contexto

En el peldaño 3, el plan describía correctamente `calcular_total_linea` («el precio con IVA de (precio unitario × cantidad)»), pero el modelo de código de 3B la implementó como `calcular_precio_con_iva(precio_unitario) * cantidad`. Lo hizo tanto al implementar como al corregir y al reimplementar desde cero ([ADR 0027](0027-reimplementar-desde-cero.md)): el modelo no interpreta bien la frase. Los modelos pequeños entienden mejor el código que el lenguaje natural.

## Decisión

1. **Campo opcional `formula` en cada función del plan:** una expresión Python de una línea que calcula el resultado a partir de los parámetros y, si hace falta, de otras funciones del sistema. Por ejemplo, `calcular_precio_con_iva(precio_unitario_sin_iva * cantidad)` o `round(precio * 1.21, 2)`. El planificador la escribe cuando el cálculo se puede expresar en una línea, y siempre que la función use otra del sistema.
2. **Validación determinista** en `validar_plan`: la fórmula debe ser una expresión Python válida que solo use los parámetros de la función, otras funciones del plan, literales y `round`, `min`, `max`, `abs`, `sum`, `len`, `int`, `float` y `str`. Si no cumple, se descarta con una normalización registrada; no invalida el plan, porque es una ayuda.
3. **Propagación:** la fórmula aparece en el docstring del stub (`Fórmula: ...`), así que la ven la implementación y la reimplementación. `contexto_fallo` también la incluye para la corrección.
4. Las validaciones de entrada (como `ValueError` si la cantidad es menor que 1) siguen en la descripción: la fórmula solo cubre el cálculo del resultado.

## Alternativas consideradas

- **Pedir la llamada como código dentro de la descripción:** no se puede validar ni separar del resto del texto.
- **Generar la implementación directamente desde la fórmula, sin LLM:** atractivo para funciones de una línea, pero no cubre las validaciones ni los casos especiales; queda como posible siguiente paso si la fórmula resulta fiable.

## Consecuencias

- El modelo general tiene una tarea más en el plan; es opcional y, si sale mal, se descarta sin rechazar el plan.
- Si la fórmula del plan es incorrecta, la implementación la seguirá; los tests (escritos aparte) lo detectarán.
