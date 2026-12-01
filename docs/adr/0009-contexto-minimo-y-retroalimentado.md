# ADR 0009 — Contexto mínimo y retroalimentado para el LLM

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0002](../prd/0002-constructor-de-sistemas-con-llms-pequenos.md), [H005](../historias/H005-contexto-retroalimentado-y-bloques-anclados.md). Amplía el [ADR 0005](0005-llm-con-salida-por-esquema-y-cache.md).

## Contexto

Los LLMs pequeños se enredan cuando reciben mucho contexto o un historial que crece. Para que una red guíe a un modelo pequeño, cada llamada debe contener exactamente lo necesario: la tarea, los datos relevantes, las reglas con las que se juzgará su respuesta y lo que falló en el intento anterior.

## Decisión

1. **Aplanado de objetos en facts.** Cuando un valor con forma de objeto se guarda en un fact (resultado de herramienta, salida del LLM, elemento de `foreach`, `writes`), se guarda entero en su clave y, además, cada campo en `clave.campo`, de forma recursiva para objetos anidados (las listas no se aplanan). Así, `pruebas.ok` o `fn.nombre` se usan directamente en condiciones y plantillas.
2. **Entradas por prefijo.** En `llm.inputs`, una clave terminada en `.*` incluye todos los facts aplanados con ese prefijo (por ejemplo `fn.*`). El LLM sigue viendo solo lo que su célula declara.
3. **Reglas visibles.** `llm.rules` es una lista de textos que se incluyen en el prompt como "tu respuesta se validará con estas reglas". Son las reglas que comprobarán la célula o las siguientes (sintaxis, firma, tests); el LLM las conoce de antemano.
4. **Retroalimentación por facts.** El error de una vuelta anterior (por ejemplo `implementar.cambio.error`) se pasa como entrada en la siguiente vuelta del `loop`. Como cambia la entrada, cambia la clave de la caché y el LLM recibe un prompt distinto, no la misma respuesta cacheada.
5. **Esquemas anidados.** La salida del LLM admite objetos y listas anidados (`properties`, `required`, `items`, `minItems`, `maxItems`), validados por el motor, para planes estructurados.
6. **Modelo por dominio.** `domain.json` puede fijar `"model"` (por ejemplo `qwen2.5-coder:7b` para escribir código); la CLI lo sobrescribe con `--model`.
7. **Contexto desde ficheros.** En la CLI, `--set clave=@ruta` carga el contenido de un fichero como valor del fact (por ejemplo, unos requisitos en Markdown).

## Alternativas consideradas

- **Pasar la pizarra entera al LLM:** contexto demasiado grande y ruidoso para modelos pequeños.
- **Historial de conversación por célula:** vuelve al problema original del contexto acumulado.
- **Plantillas de prompt libres por célula:** más flexibles, pero cada red reinventaría el formato; con `instructions` + `inputs` + `rules` el prompt es uniforme.

## Consecuencias

- Las claves de los facts forman el "cableado" entre células: qué produce cada una y qué consume la siguiente.
- Un objeto grande aplanado genera muchas claves; la traza las muestra todas.
