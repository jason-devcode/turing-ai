# ADR 0016 — El progreso de un bucle con rotación incluye lo que queda por intentar

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H011](../historias/H011-atasco-por-grupos-y-decimales.md). Ajusta el uso del detector de atasco ([ADR 0006](0006-iteracion-loop-y-foreach.md)) en el ciclo de corrección ([ADR 0012](0012-retroalimentacion-del-ciclo-de-correccion.md), [ADR 0015](0015-acotar-salidas-y-priorizar-correcciones.md)).

## Contexto

En la ejecución de H010, el ciclo de corrección se detuvo por atasco tras 4 vueltas. Cada vuelta corrigió una función distinta (la rotación funcionaba), pero ninguna corrección cambió los fallos. Como el progreso del bucle era solo la firma de los fallos, tres vueltas sin cambios bastaron para declarar atasco, aunque quedaban funciones que no se habían intentado nunca.

## Decisión

El valor de progreso de un bucle que rota entre objetivos refleja también **lo que queda por intentar**:

- `elegir_fallo` añade al fallo elegido `grupos_sin_intentar`: el número de grupos sin ningún intento previo, contando el elegido.
- En `fase_correccion`: `progress = str(get('pruebas.firma')) + '#' + str(get('fallo.grupos_sin_intentar'))`.

Mientras se va intentando un grupo nuevo en cada vuelta, el progreso cambia y no hay atasco. Cuando ya se han intentado todos los grupos y los fallos no cambian durante `patience` vueltas, sí lo hay. `max_iter` sigue siendo el límite absoluto.

Es una aplicación del principio general: **el progreso de un bucle debe medir todo lo que puede hacerle avanzar**, no solo el resultado final.

## Alternativas consideradas

- **Subir `patience`:** retrasa la detección también en los casos de atasco real.
- **Desactivar la detección de atasco en la corrección:** el bucle siempre llegaría a `max_iter`, aunque repitiera lo mismo.

## Consecuencias

- El ciclo de corrección puede llegar a `max_iter` (8) cuando hay muchas funciones con fallos. Sigue acotado.
