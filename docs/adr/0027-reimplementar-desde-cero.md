# ADR 0027 — Reimplementar desde cero cuando las correcciones de la implementación no tienen efecto

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H021](../historias/H021-empezar-por-una-funcion.md) (peldaño 3). Amplía el ciclo de corrección ([ADR 0012](0012-retroalimentacion-del-ciclo-de-correccion.md), [ADR 0015](0015-acotar-salidas-y-priorizar-correcciones.md)).

## Contexto

En el peldaño 3, el modelo de código implementó `con_iva(precio_unitario) × cantidad` en lugar de `con_iva(precio_unitario × cantidad)`, aunque la descripción del plan lo decía literalmente. Al corregir, recibía el código existente y lo parcheaba (ajustaba el redondeo), sin replantear la fórmula. Tras dos correcciones sin efecto, el objetivo obligado pasaba al test, que era correcto. La hipótesis: **el modelo se ancla al código que ve**.

## Decisión

1. **Nuevo objetivo `reimplementar`.** `objetivo_obligado` sigue esta secuencia para cada test que falla:
   - tras 2 correcciones de la implementación sin efecto, y si todavía no se ha reimplementado → `reimplementar`;
   - si la reimplementación tampoco tiene efecto → `test`;
   - tras 2 correcciones del test sin efecto (sin haber agotado la implementación) → `implementacion`.
2. **Célula `reimplementar`.** El modelo de código recibe **el stub de la función** (firma, descripción, contrato y ejemplos del plan), el test que falla con su línea y su mensaje, el catálogo y las reglas, pero **no el código actual**. Devuelve la función completa, que se aplica con la misma herramienta que las correcciones (`aplicar_correccion`), con su validación, imports seguros y reversión si causa una regresión.
3. `corregir` calcula el objetivo obligado y elige la célula: `reimplementar` o `reparar`.
4. En el historial, el cambio queda como `reimplementacion`, para que no se repita.

## Alternativas consideradas

- **Más vueltas de corrección:** el modelo repite el mismo parche.
- **Reimplementar siempre en lugar de corregir:** pierde correcciones pequeñas que sí funcionan y cuesta más contexto.

## Consecuencias

- Una llamada extra como máximo por test atascado.
- Si la especificación del plan es la que está mal, reimplementar no ayuda; entonces el objetivo pasa al test.
