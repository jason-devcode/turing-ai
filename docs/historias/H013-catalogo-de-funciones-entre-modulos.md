# H013 — Catálogo de funciones del sistema e imports entre módulos

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H012](H012-datos-en-codigo-y-contrato-de-retorno.md)

## Dictado

> Sí, aplícalo

Es la respuesta a esta propuesta, hecha tras la ejecución de H012 (23/28 tests en verde):

> Darle un catálogo de las funciones del plan con su línea de import (`from calculadora_precios.precio_linea import calcular_iva`) y que el motor añada los imports que falten; rechazar con un error concreto cualquier función que redefina dentro de sí otra del plan.

## Interpretación

Al implementar o corregir una función, el modelo de código solo veía las firmas de las funciones de **su propio módulo**. Cuando necesitaba una función de otro módulo, no sabía que existía ni de dónde importarla, así que la reescribía dentro de la función, a veces incluso después del `return`. Eso causaba `UnboundLocalError` y duplicaba la lógica. Es exactamente la "relación con otras células, reglas y ficheros" de la que habla [H005](H005-contexto-retroalimentado-y-bloques-anclados.md): el contexto debe incluir las relaciones con el resto del sistema.

Tres piezas ([ADR 0018](../adr/0018-catalogo-de-funciones-e-imports-automaticos.md)):

1. **Catálogo.** El contexto de implementación y de corrección incluye una línea por cada función del plan: `from paquete.modulo import nombre  # firma -> devuelve`.
2. **Imports automáticos.** Si la función llama a una función del plan que está en otro módulo, el motor añade el import de forma determinista. El LLM no tiene que escribirlo.
3. **Redefiniciones prohibidas.** Si la función define dentro de sí otra función con el nombre de una función del plan, se rechaza con un error concreto: "no redefinas X: ya existe en paquete.modulo; llámala directamente".

## Historias de usuario

### H013.1 — Ver el resto del sistema

Como **LLM pequeño que implementa una función**, quiero saber qué otras funciones existen en el sistema, qué hacen y cómo importarlas, para reutilizarlas en lugar de reescribirlas.

- [x] `contexto_funcion` y `contexto_fallo` incluyen `catalogo`: import, firma y `devuelve` de cada función del plan (salvo la propia).
- [x] `implementar` y `reparar` reciben el catálogo con la instrucción de llamar a esas funciones y no redefinirlas.

### H013.2 — Imports sin intervención del LLM

Como **usuario**, quiero que los imports entre módulos del sistema los ponga el motor, para que una función no falle por un import olvidado.

- [x] `implementar_funcion` y `aplicar_correccion` detectan las llamadas a funciones del plan de otros módulos y añaden sus imports.

### H013.3 — Sin redefiniciones

Como **usuario**, quiero que se rechace una implementación que redefine dentro de sí una función del sistema, para no duplicar lógica ni provocar errores de ámbito.

- [x] Error concreto con el módulo correcto de la función.

### H013.4 — Nueva ejecución real

- [x] Ejecución en la Terminal con `--trace` y comparación con H012.

#### Resultados (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, sin caché)

La primera ejecución con el catálogo destapó tres problemas de robustez, corregidos en esta misma historia:

1. **El modelo copió las líneas del catálogo como imports**, incluida una que importaba el módulo desde sí mismo (import circular). Corrección: los imports propuestos se limpian de forma determinista (sin comentarios, sin el propio módulo, sin nombres ya definidos o importados).
2. **La red se cayó** porque una herramienta lanzó una excepción no prevista: la traza apuntaba al bloque de imports y `aplicar_correccion` lo trató como si fuera una función. Correcciones: el registro de herramientas convierte cualquier excepción en un error del paso (la red nunca se cae por una herramienta), y una corrección que apunta a un bloque que no es una función busca la función que llama el test.
3. **Planes rechazados por funciones repetidas** en varios módulos con la misma firma (el modelo lista en un módulo funciones que solo usa) y por firmas con un nombre distinto al de la función. Corrección ([ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md)): se conserva una sola copia en el módulo más afín, y el nombre de la función manda sobre el de la firma.

| Métrica | H012 | H013 (última ejecución) |
|---|---|---|
| Plan | válido al 1.er intento, 10 funciones | válido al 1.er intento, 7 funciones (duplicados normalizados) |
| Tests en verde | 23/28 (82 %) | 12/21 (57 %) |
| Errores del motor / propuestas rechazadas | 0 / 0 | 0 / 0 |
| Funciones redefinidas dentro de otras | 3 errores | 0 |

**Observación importante:** el plan cambia mucho entre ejecuciones (de 6 a 11 funciones, con módulos distintos) aunque se use `temperature=0` y `seed` fija, así que el porcentaje de tests en verde varía mucho de una ejecución a otra. Los fallos que quedan ya no son mecánicos, sino **semánticos**: tests e implementación no se ponen de acuerdo en el resultado esperado (`0.0 != 3.0`, IVA calculado sobre bases distintas), y el modelo de 3B no sabe decidir cuál de los dos tiene razón.

## Trazabilidad

- [ADR 0018](../adr/0018-catalogo-de-funciones-e-imports-automaticos.md), [ADR 0009](../adr/0009-contexto-minimo-y-retroalimentado.md), [ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md).
