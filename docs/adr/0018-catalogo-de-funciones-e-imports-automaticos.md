# ADR 0018 — Catálogo de funciones del sistema e imports automáticos

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H013](../historias/H013-catalogo-de-funciones-entre-modulos.md). Amplía el [ADR 0009](0009-contexto-minimo-y-retroalimentado.md) (contexto mínimo) y aplica el [ADR 0014](0014-normalizacion-determinista-antes-que-reintento.md).

## Contexto

En la ejecución de H012, `calcular_precio_pedido` necesitaba `calcular_descuento_pedido` y `calcular_iva`, que estaban en otros módulos. El modelo no lo sabía, porque solo veía las firmas de su módulo. Redefinió ambas dentro de la función, después del `return`, lo que provocó `UnboundLocalError` en 3 tests, y las 8 vueltas de corrección repitieron el mismo patrón.

## Decisión

1. **Catálogo en el contexto.** `contexto_funcion` (implementación) y `contexto_fallo` (corrección) reciben las funciones del plan y devuelven `catalogo`, una línea por función salvo la propia:

   ```text
   from calculadora_precios.precio_pedido import calcular_iva  # calcular_iva(subtotal: float) -> float — importe del IVA en euros
   ```

   Es contexto mínimo: una línea por función, sin código.
2. **Imports automáticos (deterministas).** Tras validar el código propuesto, `implementar_funcion` y `aplicar_correccion` buscan las llamadas a funciones del plan (`ast.Call` con un nombre del plan) que estén en **otro** módulo y no estén definidas localmente, y añaden su `from … import …` con `ensure_imports`. Las del mismo módulo no necesitan import.
3. **Redefiniciones prohibidas.** Si la función propuesta contiene una definición anidada con el nombre de una función del plan, se rechaza con un error que indica el módulo donde ya existe y que basta con llamarla.

## Alternativas consideradas

- **Dar al LLM el código completo de los otros módulos:** contradice el contexto mínimo y no cabe para un 3B.
- **Un único módulo para todo el sistema:** evita los imports, pero va contra la granularidad que pide el PRD 0002.
- **Pedir al LLM que escriba los imports:** es justo lo que fallaba; además, el motor sabe dónde está cada función.

## Consecuencias

- Pueden aparecer imports circulares si dos módulos se usan mutuamente. Se detectan como error al ejecutar los tests y los trata el ciclo de corrección.
- El catálogo crece con el número de funciones del plan; con el máximo de 4 módulos × 5 funciones son 20 líneas.
