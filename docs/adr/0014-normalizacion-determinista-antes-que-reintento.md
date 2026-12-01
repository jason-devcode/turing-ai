# ADR 0014 — Normalización determinista antes que reintento

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H009.3](../historias/H009-combinar-modelos-por-tarea.md). Desarrolla el [ADR 0002](0002-el-llm-propone-el-motor-decide.md).

## Contexto

En la prueba con `qwen2.5-coder:3b`, el plan era correcto salvo un identificador con tilde (`línea_supera_100_unidades`). El validador lo rechazó con un mensaje genérico ("debe ser snake_case en minúsculas"). El modelo devolvió **el mismo identificador en los tres intentos** y la red terminó sin construir nada. Un modelo pequeño no siempre sabe aplicar una regla abstracta a su propia salida, aunque el error sea trivial.

## Decisión

Principio: **lo que el motor puede arreglar de forma determinista, lo arregla el motor; el LLM solo recibe los errores que requieren criterio**. Y esos errores deben ser concretos.

1. **Normalización.** Las herramientas que validan lo que propone el LLM normalizan los defectos mecánicos antes de juzgar. En `validar_plan`, los identificadores (paquete, módulos, funciones, ids de reglas) pasan por: quitar tildes (Unicode NFKD → ASCII), minúsculas, caracteres no válidos → `_`, `_` repetidos colapsados, y prefijo `_` si empiezan por dígito. El nombre de la función en la firma se ajusta al nombre normalizado.
2. **Transparencia.** Cada normalización se registra en el resultado (`plan.normalizaciones`: `"'línea_supera_100_unidades' → 'linea_supera_100_unidades'"`) y queda en la traza.
3. **Errores concretos.** Cuando un defecto no se puede normalizar (palabra reservada, nombre que choca con la biblioteca estándar, duplicado), el error dice qué valor falla y propone uno válido. Por ejemplo: *"paquete 'json' choca con la biblioteca estándar; usa por ejemplo 'json_app'"*.

## Alternativas consideradas

- **Solo mejorar el mensaje de error:** ayuda, pero sigue gastando llamadas al LLM en algo mecánico, y un modelo pequeño puede no corregirlo igualmente.
- **Normalizar en silencio:** oculta cambios que el usuario debería conocer.

## Consecuencias

- Menos reintentos en errores mecánicos, sobre todo con modelos pequeños.
- Cada nueva validación de salida del LLM debe preguntarse primero si el defecto se puede normalizar.
