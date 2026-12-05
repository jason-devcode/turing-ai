# ADR 0036 — En una CLI, el motor genera el despachador y el modelo implementa una función por orden

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Relacionado con:** [ADR 0034](0034-arquetipo-cli.md) (arquetipo CLI), [ADR 0033](0033-escenarios-del-usuario-como-aceptacion.md), [H026](../historias/H026-diagnostico-peldano-8.md), [H022](../historias/H022-parches-frente-a-soluciones.md) (capa 3)

## Contexto

El diagnóstico del peldaño 8 ([H026](../historias/H026-diagnostico-peldano-8.md)) muestra que casi todos los fallos se concentran en `main`, una función de más de 80 líneas que interpreta la orden, valida, carga, guarda e imprime:

- la costumbre de `sys.argv` (`if len(argv) < 2`) rechaza órdenes de una palabra, aunque el contrato diga que `argv[0]` es la orden;
- el modelo inventa órdenes (`vender`) que el contexto dice que no son válidas;
- corregir una función tan larga es difícil para un modelo de 3B: la copia sin cambiarla o la edita en el sitio equivocado.

## Decisión

1. **El plan de una CLI tiene una función por orden** en el módulo `cli`: `orden_<palabra>(args: list[str]) -> int`, donde `args` son las palabras que siguen a la orden. **Las crea el motor:** el planificador solo da la lista de órdenes (`ordenes`), y cada una tiene que aparecer en la especificación de la CLI (la sección del contexto de `main`); una palabra que solo sale en un escenario, por ejemplo como orden no válida, se descarta. Cada función de orden recibe como especificación la sección del contexto que la describe. (Primera versión: se pedía al planificador que propusiera las funciones; en las 3 repeticiones de la medición del 2026-12-04 propuso un único `main`, que no cabía en 40 líneas.)
2. **El motor genera `main`** de forma determinista: un diccionario `ORDENES = {"alta": orden_alta, …}`; si `argv` está vacío o la orden no existe, escribe el mensaje de orden no válida del contexto (`mensaje_orden_no_valida` del plan, anclado al contexto) y devuelve 1; si existe, devuelve lo que devuelva su función. `main` no se implementa ni se corrige con el modelo.
3. **Tests:** los de las funciones de orden son los escenarios del usuario (como `main` en [ADR 0034](0034-arquetipo-cli.md)); el modelo no escribe tests de la CLI.
4. **Quien implementa `orden_X` recibe los tests de escenario que ejecutan esa orden** (los que llevan su etiqueta `[orden_X]`) y la sección del contexto que la describe ([ADR 0040](0040-seccion-del-contexto-por-funcion.md)).
5. **Corrección dirigida:** cada comprobación del test de escenario lleva la función de su orden (`[orden_alta] la orden 'alta A1 Mesa 50 3' debía escribir…`), y la corrección va a esa función, no a `main`.

## Consecuencias

- Desaparecen por construcción la costumbre de `sys.argv` y las órdenes inventadas: eso ya no lo escribe el modelo.
- Cada pieza que escribe el modelo mide 5–15 líneas, y un fallo del escenario apunta a la orden concreta.
- Es el patrón general de los arquetipos: el motor escribe el esqueleto y la interfaz; el modelo, las piezas pequeñas.
