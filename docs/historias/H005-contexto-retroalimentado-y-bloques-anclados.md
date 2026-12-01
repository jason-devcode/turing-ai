# H005 — Contexto retroalimentado para LLMs pequeños y bloques anclados

- **Estado:** En curso
- **Fecha:** 2026-12-01
- **Aclara:** [H004](H004-red-que-escribe-codigo-python.md)

## Dictado

> El objetivo de este sistema es que sea una red de reglas o contextos que ayuden a LLMs pequeños como qwen a no enredarse por el poco contexto que manejan si no que sea un contexto retroalimentativo a traves de las celulas, sus reglas, sus relaciones con otras celulas, con otras reglas, con otros ficheros, de modo que al final pueda construir sistemas completos, no importa si los ficheros de codigo deben ser muy granulares o pequeños para que no pierda el hilo aunque en principio lo ideal es que pueda leer bloques de contenido en ficheros como bloques de codigo, bloques de texto, etc, pero teniendo en cuenta las diferencias que se pueden llegar a presentar por ejemplo los numeros de linea de un bloque pueden llegar a cambiar entonces debe tener mas informacion para poder encontrar lo que necesita y donde necesita modificar y que sepa que modificar talvez haciendo una etapa de test antes de la modificación o algo por el estilo
>
> Y que a su vez para estos sistemas que construye tambien pueda crear las redes de celulas para estos nuevos sistemas

## Interpretación

Este dictado define el **propósito del proyecto**, no solo del dominio `dev_python`:

1. **Contexto retroalimentado, no acumulado.** El LLM pequeño no recibe un historial creciente. Cada célula le da solo lo que necesita: su tarea, las reglas con las que se validará su salida, los bloques de fichero relevantes y el resultado de la vuelta anterior. Las relaciones entre células, reglas y ficheros son las que conducen el contexto ([ADR 0009](../adr/0009-contexto-minimo-y-retroalimentado.md)).
2. **Construir sistemas completos con ficheros granulares.** Se prefieren módulos y funciones pequeñas para que cada paso quepa en el contexto del modelo.
3. **Bloques de contenido anclados.** Los ficheros se leen como bloques (código, secciones de texto, bloques de código en Markdown, párrafos). Como los números de línea cambian, cada bloque se identifica por su ruta, tipo, firma y hash del contenido; las líneas son solo informativas ([ADR 0007](../adr/0007-bloques-anclados.md)).
4. **Saber dónde y qué modificar.** El bloque a corregir se deduce del traceback del test que falla. La edición solo se aplica si el bloque sigue siendo el que se leyó (mismo hash).
5. **Etapa de test antes de la modificación.** Se interpreta de dos formas complementarias ([ADR 0010](../adr/0010-construccion-guiada-por-tests.md)):
   - los tests se escriben **antes** que la implementación (a partir del contexto);
   - antes de aplicar una corrección se conoce el estado de los tests, y después se compara: si una corrección rompe tests que pasaban, se revierte.
6. **Redes para los sistemas construidos.** Igual que en H004.5, generalizado: cualquier sistema construido puede tener su propia red de células ([ADR 0011](../adr/0011-generacion-de-redes-de-celulas.md)).

## Historias de usuario

### H005.1 — Contexto mínimo por paso

Como **LLM pequeño dentro de la red**, quiero recibir solo los datos de mi paso, las reglas que validarán mi respuesta y el error de mi intento anterior, para no perder el hilo.

- [ ] La sección `llm` admite entradas por prefijo (`fn.*`) y una lista de `rules` que se incluyen en el prompt.
- [ ] Los reintentos dentro de un `loop` reciben el error de la vuelta anterior como entrada.

### H005.2 — Leer ficheros por bloques

Como **célula que inspecciona ficheros**, quiero obtener el índice de bloques de un fichero y leer solo el bloque que necesito, para trabajar con poco contexto.

- [ ] Python: docstring, imports, funciones, clases, métodos, asignaciones y otros bloques.
- [ ] Markdown: secciones anidadas por encabezados y bloques de código.
- [ ] Texto: párrafos.
- [ ] Cada bloque informa de ruta, tipo, firma, hash y líneas.

### H005.3 — Encontrar un bloque aunque cambien las líneas

Como **célula que modifica código**, quiero localizar un bloque aunque se haya movido o renombrado, para no depender de los números de línea.

- [ ] Se busca por ruta, después por hash, firma, nombre y similitud, y se informa de qué método lo encontró.

### H005.4 — Modificar solo si sigue siendo el mismo bloque

Como **usuario**, quiero que una edición se rechace si el bloque cambió desde que se leyó, para que el LLM no modifique algo que no ha visto.

- [ ] La edición recibe el hash esperado; si no coincide, devuelve un conflicto y no escribe.
- [ ] Una edición que deja un fichero Python con errores de sintaxis no se escribe.

### H005.5 — Tests antes de modificar y sin regresiones

Como **usuario**, quiero que se escriban tests antes de implementar y que una corrección que rompe tests que pasaban se revierta, para que el sistema avance sin retroceder.

- [ ] Los tests se generan antes que la implementación.
- [ ] Tras cada corrección se comparan los resultados con la ejecución anterior y se revierte si hay regresiones.

### H005.6 — Redes para los sistemas construidos

Como **usuario**, quiero que cada sistema construido tenga su propia red de células, para seguir razonando sobre él con BrainContext.

- [ ] Ver H004.5.

## Trazabilidad

- [PRD 0002](../prd/0002-constructor-de-sistemas-con-llms-pequenos.md); ADRs [0007](../adr/0007-bloques-anclados.md), [0009](../adr/0009-contexto-minimo-y-retroalimentado.md), [0010](../adr/0010-construccion-guiada-por-tests.md), [0011](../adr/0011-generacion-de-redes-de-celulas.md).
