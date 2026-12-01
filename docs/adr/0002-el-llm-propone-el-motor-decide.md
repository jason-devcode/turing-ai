# ADR 0002 — El LLM propone, el motor decide

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0001](../prd/0001-red-de-celulas-deterministas.md). Sustituye al "modo builder" (el LLM rellenaba un borrador con `op`/`next_ref` mediante herramientas del motor).

## Contexto

Con el modelo anterior el LLM elegía la ruta (`next`/`call`/`return`/`emit`), comparaba valores y redactaba la conclusión. Con un modelo local de 7B:

- el camino variaba entre ejecuciones aunque `temperature=0` y `seed` fueran fijos;
- terminaba antes de tiempo o repetía llamadas, y el motor necesitaba guardas específicas para corregirlo;
- ofrecerle más herramientas empeoraba la elección, no la mejoraba.

## Decisión

Se separan las responsabilidades de cada célula en capas, y **solo una** usa el LLM:

| Capa | Quién la ejecuta | Determinista |
|------|------------------|--------------|
| `sense` (percibir el entorno con herramientas declaradas) | Motor | Sí |
| `llm` (interpretar algo ambiguo, con salida por esquema) | LLM, validado por el motor | Reproducible (ver ADR 0005) |
| `checks` (reglas y heurísticas) | Motor | Sí |
| `writes` (derivar facts) | Motor | Sí |
| `conclusion` / `summary` (plantillas) | Motor | Sí |
| `edges` (a qué células dispararse) | Motor | Sí |

El LLM **nunca** elige la siguiente célula ni decide cuándo termina la red. Si una decisión de ruta depende de una interpretación, el LLM produce un fact (por ejemplo `intent = "devolucion"`) y una condición del motor decide la ruta sobre ese fact.

Las herramientas no se ofrecen al LLM para que elija: las declara la célula y las ejecuta el motor.

## Alternativas consideradas

- **Mantener el LLM como orquestador y añadir más guardas:** cada guarda es un parche específico del dominio dentro del motor; no escala a varias redes.
- **Darle al LLM un catálogo amplio de herramientas (function calling):** con modelos pequeños aumenta los errores de selección y de formato; sigue sin ser determinista.
- **Eliminar el LLM por completo:** pierde la capacidad de interpretar texto libre, que es necesaria en dominios de negocio.

## Consecuencias

- Una red sin células `llm` es completamente determinista y se puede testear sin Ollama.
- Las células son más explícitas: hay que escribir las reglas en lugar de describirlas en lenguaje natural para el LLM.
- Se elimina el modo builder y las guardas específicas (`RULE_SYMBOL_HINTS`, validación de `check_config`).
