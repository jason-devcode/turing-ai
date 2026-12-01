# ADR 0011 — Generación de redes de células por el propio sistema

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0002](../prd/0002-constructor-de-sistemas-con-llms-pequenos.md), [H004.5](../historias/H004-red-que-escribe-codigo-python.md), [H005.6](../historias/H005-contexto-retroalimentado-y-bloques-anclados.md)

## Contexto

Los sistemas que construye BrainContext deben tener su propia red de células con su lógica de negocio. Pedir a un modelo pequeño que escriba el JSON completo de un dominio produce errores de estructura con frecuencia.

## Decisión

**El LLM escribe solo las partes mínimas; el motor ensambla y valida.**

1. Por cada regla de negocio del plan (`foreach` → `loop` hasta que sea válida), el LLM devuelve una salida con esquema:
   - `hechos`: los datos que necesita la regla, como lista de `{clave, tipo, ejemplo}`;
   - `condicion`: una expresión del lenguaje de BrainContext sobre esas claves;
   - `si_cumple` y `si_incumple`: textos de conclusión.
2. Una herramienta del dominio construye la célula JSON de forma determinista (un `check` `cumple` con la condición y una conclusión con los dos textos), y comprueba:
   - que la condición compila con `compile_expr`;
   - que todas las claves que usa (`referenced_facts`) están declaradas en `hechos`;
   - que la condición se evalúa sin error con los valores de ejemplo.
   Si algo falla, devuelve el error y el `loop` lo pasa al LLM en el siguiente intento.
3. Al terminar, otra herramienta escribe `domain.json` (con los valores de ejemplo como facts iniciales y `permissions` vacíos) y una célula raíz que dispara todas las reglas y resume cuántas se cumplen. Después valida el dominio completo con `load_domain` y lo ejecuta con el motor.
4. La red se guarda en `<proyecto>/brain/` y se ejecuta con `python -m braincontext <proyecto>/brain`.

## Alternativas consideradas

- **Que el LLM escriba el JSON completo de cada célula:** más flexible, pero los modelos pequeños fallan en la estructura; además, la validación posterior solo podría rechazar, no guiar.
- **Generar código Python con las reglas:** pierde las ventajas de la red declarativa (trazas, validación y determinismo).

## Consecuencias

- Las redes generadas son sencillas (raíz + una célula por regla). Redes más ricas (bifurcaciones o heurísticas) quedan para una ampliación posterior.
- Toda red generada pasa la misma validación que una escrita a mano.
