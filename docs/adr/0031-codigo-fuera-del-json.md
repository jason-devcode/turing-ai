# ADR 0031 — El código del LLM viaja como texto, no dentro de JSON

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H025](../historias/H025-peldanos-de-aplicacion.md) (peldaño 6), [H022](../historias/H022-parches-frente-a-soluciones.md), [ADR 0005](0005-llm-con-salida-por-esquema-y-cache.md) (salida por esquema), [ADR 0029](0029-validacion-con-herramientas-estandar.md)

## Contexto

Con ADR 0030, el peldaño 6 ya tiene plan, y la implementación de guardar y cargar es correcta. Pero los tests de `guardar_inventario` no se insertan. Al reproducir ese caso con 3 semillas, los fallos no eran de lógica, sino de **forma**:

- El modelo escribe un fichero entero (`import …`, una línea `class` sin cuerpo y métodos sin sangrar) en lugar de solo los métodos.
- Pone los imports como `["tempfile", "os"]` en lugar de líneas `import`.
- Escribe `'[\n    {\n …'` con la intención de escapar los saltos de línea dentro de una cadena de Python. Como el código viaja dentro de una cadena JSON, ese `\n` se decodifica como un salto de línea real y la cadena se parte (`unterminated string literal`). La respuesta en crudo lo confirma. A temperatura 0 los reintentos repiten exactamente lo mismo, y ni el mensaje de error ni las instrucciones extra lo cambian.

Cada uno de estos fallos tiene un arreglo puntual (quitar la línea `class`, aceptar nombres de módulo, volver a escapar las cadenas), y cada arreglo es otro parche sobre la salida. La causa común es el canal: **todo el código que escribe el LLM viaja como una cadena dentro de un JSON con esquema**, junto con su lista de reglas. Para un modelo de 3B eso suma dos niveles de escape y un formato artificial. Es un problema conocido: Aider midió en 2024 que varios modelos escriben peor código y con más errores de sintaxis y de escape cuando lo devuelven dentro de JSON que como texto.

## Decisión

1. **Salida de tipo `code` en el motor.** Una célula `llm` puede declarar un campo de salida `{"type": "code", "language": "python"}`, como máximo uno. Entonces se llama a Ollama sin `format` y la respuesta es texto: primero una línea `campo: valor` por cada metadato pequeño (por ejemplo, `objetivo: test` en la corrección) y después un único bloque ```python con el código. El motor separa los metadatos del bloque y los valida con el esquema. Si falta el bloque, es un error y se reintenta. Las células de decisión (enums, listas cortas, planes) siguen con JSON y esquema.
2. **Las cuatro células que escriben código** (`escribir_test`, `implementar`, `reparar` y `reimplementar`) usan esa salida. `escribir_ejemplos` no escribe código y sigue con JSON.
3. **Los imports forman parte del código**, como en un fichero normal. Las herramientas los separan con `ast` (los del plan van dentro de la función, los de la biblioteca estándar a la cabecera) y los validan ruff y la comprobación de importación ([ADR 0029](0029-validacion-con-herramientas-estandar.md)). Desaparece el campo `imports`.
4. **Formato natural de los tests:** se acepta un módulo de tests estándar (imports, los métodos sueltos o dentro de una clase `TestCase` y el `if __name__ == "__main__"` final). Una sola función (`_bloque_de_tests`) lo interpreta para la inserción y para la corrección de tests.
5. **Los datos con etiquetas en lenguaje natural.** En las células de código, las entradas se presentan como una ficha (`- nombre: guardar_inventario`) y no como un JSON con raíz `datos` ni con claves internas como `fn.nombre`, que parecen rutas de atributos de Python. El motor traduce las claves a etiquetas en la ficha y en las instrucciones a la vez. Si aun así el modelo escribe `fn.X(...)`, ruff da el error exacto (F821).
6. **Una sola fuente de verdad por test:** el test de una función se basa en el contrato de esa función (descripción, lo que devuelve o su efecto, y ejemplos). La célula de tests ya no recibe las reglas de negocio globales, que hacían inventar requisitos (por ejemplo, que `guardar_inventario` validara precios).

### Cómo se llegó (caso concreto antes de medir)

| Paso | Peldaño 6 (3 ejecuciones) |
|---|---|
| Código dentro de JSON | Los tests de `guardar` no compilaban en 2 de 3 semillas (doble escape `\n`) |
| Código como texto | Éxito: 75 %, 50 % y 50 %. Faltaban tests de varias funciones: el modelo escribía `datos.fn.X(...)` / `fn.X(...)` y módulos de tests con `__main__` |
| + etiquetas naturales y módulo de tests estándar | 4/4 funciones con tests al primer intento; éxito: 100 %, 83,3 % y 83,3 % (tests que exigían a `guardar` validar precios) |
| + el contrato de la función como única fuente de verdad, y la corrección de tests con el mismo contrato | **100 % en las 3 repeticiones** |

## Alternativas consideradas

- **Seguir ajustando el prompt y la salida** (quitar la línea `class`, volver a escapar las cadenas, añadir reglas): son parches; probados aquí, no han sido eficaces.
- **Variar la semilla en los reintentos:** probado; a temperatura 0 no cambia la respuesta.
- **Un modelo de código mayor:** el de 7B es demasiado lento, y `qwen3:4b` como modelo de código salió peor (H024).

## Consecuencias

- Desaparece por construcción una clase entera de fallos: el doble escape, los ficheros envueltos en JSON y los imports en un campo aparte.
- Afecta a las cuatro células que escriben código; los peldaños 1–5 se vuelven a medir ([H025](../historias/H025-peldanos-de-aplicacion.md)).
- Se retiró el soporte de imports como nombres de módulo, que era una adaptación al contrato anterior. La «clase envolvente» deja de ser una normalización: es una de las formas aceptadas del formato natural.
