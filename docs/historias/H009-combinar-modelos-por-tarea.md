# H009 — Combinar modelos: uno general para el lenguaje y otro de código para implementar

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Relacionada con:** [H008](H008-comparar-modelos.md)

## Dictado

> Podriamos tener una combinacion entre modelos, un modelo general que entienda lenguaje natural y una vez termine de realizar el plan entonces pase la implementacion del codigo con el modelo de codigo

## Interpretación

Cada tarea del LLM la hace el modelo que mejor la resuelve:

- **Modelo general** (lenguaje natural): entender el contexto, diseñar el plan y convertir las reglas de negocio en condiciones. En `dev_python`, las células `planificar` y `celula_regla`.
- **Modelo de código**: escribir tests, implementar y corregir. En `dev_python`, las células `escribir_test`, `implementar` y `reparar`.

Se generaliza a cualquier dominio: el dominio declara **roles** de modelo (por ejemplo `lenguaje` y `codigo`) con el modelo que corresponde a cada uno, y cada célula `llm` indica qué rol usa. La CLI puede cambiar el modelo de cualquier rol sin tocar el dominio ([ADR 0013](../adr/0013-modelos-por-rol.md)).

**Modelos para las pruebas:** `qwen2.5:3b` como modelo general y `qwen2.5-coder:3b` como modelo de código, ambos instalados. No se usa el 7B ([H008](H008-comparar-modelos.md)).

**Se incluye además** una mejora detectada en la última prueba. El 3B rechazó tres planes seguidos por una tilde en un identificador (`línea_supera_100_unidades`) que no supo corregir con el mensaje de error. Lo que se puede arreglar de forma determinista lo arregla el motor (quitar tildes y normalizar a snake_case), y queda registrado; cuando hace falta devolver un error al LLM, el mensaje es concreto e incluye la corrección sugerida ([ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md)). El modelo general que hará el plan también puede escribir tildes, así que sin esta mejora la combinación fallaría en el mismo punto.

## Historias de usuario

### H009.1 — Un modelo por tipo de tarea

Como **usuario**, quiero que el plan lo haga un modelo general y el código un modelo de código, para aprovechar lo mejor de cada uno con modelos pequeños.

- [x] `domain.json` declara `models` (rol → modelo) y cada célula `llm` puede indicar su `role`.
- [x] En `dev_python`, `planificar` y `celula_regla` usan el rol `lenguaje`; `escribir_test`, `implementar` y `reparar` usan el rol `codigo`.
- [x] La traza indica qué modelo respondió en cada llamada.

### H009.2 — Cambiar modelos sin tocar el dominio

Como **usuario**, quiero elegir el modelo de cada rol desde la línea de comandos, para probar combinaciones.

- [x] `--role-model lenguaje=qwen2.5:3b --role-model codigo=qwen2.5-coder:3b` en la CLI y en el script de comparación.
- [x] Un rol que no exista en el dominio es un error de validación.

### H009.3 — El motor corrige lo mecánico

Como **LLM pequeño**, quiero que no se me rechace un plan por una tilde en un identificador, para no gastar intentos en algo que el motor puede arreglar solo.

- [x] Los identificadores del plan (paquete, módulos, funciones, ids de reglas) se normalizan: sin tildes, minúsculas y snake_case. La firma de la función se ajusta al nombre normalizado.
- [x] Las normalizaciones aplicadas quedan en el resultado (`plan.normalizaciones`).
- [x] Los errores que no se pueden normalizar incluyen una sugerencia concreta.

### H009.4 — Prueba real con la combinación

Como **usuario**, quiero ver el resultado de construir el proyecto de ejemplo con `qwen2.5:3b` + `qwen2.5-coder:3b`, para compararlo con las ejecuciones anteriores.

- [x] Tabla de métricas de `scripts/comparar_modelos.py` con esa combinación.

#### Resultado (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, sin caché)

| Métrica | 7B (red anterior al ADR 0012) | 3B + 3B (1.ª, sin normalizar `datos.fn.X`) | 3B + 3B (2.ª) |
|---|---|---|---|
| Tiempo | > 20 min | 2 min | 18 min |
| Plan | válido al 1.er intento (9 funciones) | válido al 2.º (4 funciones) | válido al 1.er intento (11 funciones) |
| Funciones con tests | 9/9 | 1/4 | 9/11 |
| Funciones implementadas | 9/9 | 4/4 | 10/11 |
| Tests en verde | 12/17 | 4/4 (de una sola función) | 30/59 |
| Respuestas inválidas del LLM | 3 | 1 | 22 |
| Red de negocio | válida, 6 reglas | válida, 3 reglas | válida, 2 de 3 reglas |

Observaciones de la 2.ª ejecución: el modelo de código genera demasiados tests (59, hasta 36 en un módulo) y respuestas desbocadas (22 JSON cortados por `num_predict`, que consumen la mayor parte del tiempo). La corrección arregla un test por vuelta, pero muchos fallos comparten la misma causa (8 por el mismo `ValueError` del tope del 30 % en una función). Una regla usó `||` (sintaxis de JavaScript) y no se pudo crear.

## Trazabilidad

- [ADR 0013](../adr/0013-modelos-por-rol.md), [ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md).
