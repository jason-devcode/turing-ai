# ADR 0035 — Las correcciones son ediciones BUSCAR/REEMPLAZAR, y el objetivo lo decide el motor cuando lo sabe

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Relacionado con:** [ADR 0031](0031-codigo-fuera-del-json.md) (código como texto), [ADR 0033](0033-escenarios-del-usuario-como-aceptacion.md) (tests protegidos), [ADR 0027](0027-reimplementar-desde-cero.md), [H025](../historias/H025-peldanos-de-aplicacion.md) (peldaño 8)

## Contexto

En el peldaño 8, el ciclo de corrección no consigue que `main` escriba el texto exacto del escenario (`Error: no se pudo dar de alta A1`), aunque el modelo explica bien la causa. La respuesta en crudo de la célula `reparar`, repetida sobre el estado real, muestra dos causas:

1. **El modelo intenta corregir un test protegido.** En 2 de 3 respuestas elige `objetivo: test` y devuelve el test de escenario reescrito, aunque escribe que «el error se debe a la implementación». La herramienta lo rechaza (el test está protegido) y la vuelta se pierde.
2. **Rehacer la función entera no cabe.** `main` tiene unas 80 líneas más el docstring. El modelo empieza a copiarla entera, la respuesta se corta en el límite de tokens y el bloque de código queda sin cerrar. Además, copiar una función larga para cambiar una línea es justo lo que un modelo de 3B hace mal: reproduce lo que recibe y no cambia lo que debía.

## Decisión

1. **El objetivo lo decide el motor cuando lo sabe.** Si el test que falla está protegido (ejemplos del plan o escenarios del usuario), el objetivo es la implementación desde el primer intento (o reimplementar, tras dos correcciones sin efecto). Cuando el objetivo está fijado, la etiqueta `objetivo` que escriba el modelo no cuenta: la edición se aplica sobre la implementación.
2. **Las correcciones son ediciones.** La célula `reparar` devuelve, dentro del bloque de código, una o varias ediciones:

   ```
   <<<<<<< BUSCAR
           print(f'Error: el código {codigo} ya existe en el inventario')
   =======
           print(f'Error: no se pudo dar de alta {codigo}')
   >>>>>>> REEMPLAZAR
   ```

   El motor las aplica sobre el bloque actual (la función o el test): el texto de `BUSCAR` tiene que aparecer en él (exacto o con distinta sangría) y una sola vez. Si no aparece o aparece varias veces, el error vuelve al modelo con el motivo concreto. El resultado pasa por la validación de siempre: sintaxis, ruff, importación y regresiones.
3. **Sigue aceptándose el bloque completo** cuando la respuesta no trae ediciones (un cambio grande puede ser más claro así). La implementación inicial y la reimplementación desde cero ([ADR 0027](0027-reimplementar-desde-cero.md)) siguen escribiendo la función entera: ahí no hay nada que buscar.

## Alternativas consideradas

- **Subir el límite de tokens:** las respuestas cabrían, pero el modelo seguiría copiando la función y sin cambiar la línea que importa.
- **Darle al modelo la línea que produce la salida** (pendiente en [docs/PENDIENTE.md](../PENDIENTE.md)): complementaria; con ediciones, el modelo ya tiene que señalar la línea que cambia.

## Consecuencias

- Las respuestas de corrección son cortas aunque la función sea larga, y cada corrección dice qué cambia.
- Desaparece la clase «el modelo corrige un test que no se puede tocar».
- Es el formato que usan herramientas de edición con LLM como Aider, probado con modelos pequeños.
