# ADR 0034 — Arquetipo de aplicación CLI: la interfaz la fija el motor

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H022](../historias/H022-parches-frente-a-soluciones.md) (capa 3: arquetipos), [H025](../historias/H025-peldanos-de-aplicacion.md) (peldaño 8), [ADR 0030](0030-nucleo-puro-y-bordes-de-entrada-salida.md), [ADR 0033](0033-escenarios-del-usuario-como-aceptacion.md)

## Contexto

En el peldaño 8 (un programa de mostrador para el inventario), dejar en manos de los modelos de 4B la forma de la aplicación produjo una cadena de fallos. Ninguno era de lógica de negocio:

- el contexto pedía `main(argv)` y el planificador inventaba `ejecutar_orden(orden, args)`, o ponía `main` en un módulo llamado `main`;
- la CLI se etiquetaba como función de `calculo` (aunque describía su efecto) y la validación le exigía «unidades» a su código de salida;
- al traducir los escenarios a llamadas a funciones, el modelo mezclaba funciones internas con la CLI, escribía los textos sin comillas y llamaba con un número de argumentos que no casaba con la firma (3 semillas, 3 intentos cada una, sin éxito);
- quien implementaba `main` no veía la especificación de la interfaz (órdenes y mensajes), escribía mal los imports de las funciones del plan y tomaba `argv[1]` como la orden, como en `sys.argv`.

## Decisión

1. **El plan declara su arquetipo** (`enum`: `biblioteca` o `cli`). Es lo único que elige el modelo; el resto de la forma lo fija el motor.
2. **En una `cli`, la interfaz es siempre `cli.main(argv: list[str]) -> int`** (de `entrada_salida`). Si el modelo propuso otra función para la CLI, o puso `main` en otro módulo, el motor la convierte en `cli.main` y conserva lo que el modelo describió; si no hay, la añade sin que cuente contra el límite de funciones. El motor añade al contrato de `main` el significado de `argv`: las palabras de la orden **sin** el nombre del programa (`argv[0]` es la orden).
3. **El tipo de función lo decide el motor a partir del efecto que el modelo describe** ([ADR 0030](0030-nucleo-puro-y-bordes-de-entrada-salida.md)): si declara un efecto real, es de `entrada_salida`, aunque la etiqueta diga `calculo`. La exigencia de unidades de «devuelve» es solo del núcleo de cálculo.
4. **Los escenarios de una CLI son pasos `{orden, salida, codigo_salida}`** que el modelo copia del contexto. El motor parte la orden en palabras y construye `main([...])` ([ADR 0033](0033-escenarios-del-usuario-como-aceptacion.md)).
5. **Quien implementa una función ve los tests de aceptación que la ejercitan**: para `main`, los escenarios, que contienen las órdenes y los mensajes exactos del contexto.
6. **Los imports de funciones del plan los decide el motor**: si el modelo escribe uno (arriba o dentro de la función), se sustituye por el correcto, porque el motor sabe en qué módulo está cada función.
7. **Mensajes de fallo útiles en los escenarios:** como los genera el motor, cada comprobación de salida dice qué orden se ejecutó, qué se esperaba, qué línea escribió el programa y en qué fragmento difieren (`difflib`).

## Alternativas consideradas

- **Traducir los escenarios a llamadas a cualquier función** (con un `enum` de funciones, contratos completos y argumentos en lista): probado con 3 semillas; el modelo seguía mezclando niveles y argumentos. Retirado.
- **Pedir el arquetipo en `--set`:** el arquetipo es una decisión del contexto («un programa que se usa escribiendo órdenes»); la elige el planificador con un `enum` y el resto lo fija el motor.

## Consecuencias

- La forma de la aplicación deja de ser una fuente de errores: el modelo describe qué hace, y el nombre, la ubicación y la firma de la interfaz los pone el motor.
- Es el primer arquetipo. Los siguientes (API HTTP y web, peldaños 10–11) seguirán el mismo patrón.
- `enum_from` (opciones de un `enum` que se rellenan con un fact al ejecutar) queda como capacidad general del motor.
