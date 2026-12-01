# ADR 0003 — Estado como pizarra de facts

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0001](../prd/0001-red-de-celulas-deterministas.md), [ADR 0002](0002-el-llm-propone-el-motor-decide.md)

## Contexto

El estado era un único texto `conclusion` que cada célula sobrescribía. Las conclusiones de las ramas anteriores se perdían y las decisiones se tomaban interpretando texto.

## Decisión

El estado de una ejecución es una **pizarra de facts**: un diccionario plano `clave → valor` con valores JSON (número, texto, booleano, lista, objeto, nulo).

- Las claves usan puntos como espacio de nombres: `regla_retries.ok`, `config.MAX_RETRIES`.
- Por defecto, lo que produce una célula se guarda bajo su id (`<célula>.<check>`), así dos células no se pisan.
- Las condiciones y plantillas leen facts por su clave (`regla_retries.ok == false`).
- Las conclusiones de texto son una **vista** de los facts (plantillas), no el estado. Se acumulan en orden de disparo; nunca se sobrescriben.
- Leer un fact inexistente no es un error silencioso: en una condición (`when`) cuenta como no cumplida, en un check da `null` (desconocido) y queda en la traza.

## Alternativas consideradas

- **Lista de conclusiones de texto acumuladas:** arregla la pérdida de información pero las decisiones seguirían dependiendo de interpretar texto.
- **Estado anidado por célula (dict de dicts):** más difícil de referenciar en expresiones y de mostrar en trazas.

## Consecuencias

- Las decisiones se toman sobre datos tipados, por lo que son exactas.
- Cada célula debe declarar qué facts produce; las claves se convierten en el "contrato" entre células.
