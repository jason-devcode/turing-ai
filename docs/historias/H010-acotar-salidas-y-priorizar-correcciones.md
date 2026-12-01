# H010 — Acotar las salidas del modelo de código y priorizar las correcciones

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H009.4](H009-combinar-modelos-por-tarea.md)

## Dictado

> Sí, aplícalas

Es la respuesta a esta propuesta, hecha tras la ejecución con `qwen2.5:3b` + `qwen2.5-coder:3b` (18 min, 30/59 tests en verde):

1. Máximo 3 tests por función (el motor se queda con los 3 primeros si llegan más, y se le dice al LLM).
2. Límite de longitud de respuesta más bajo para el rol de código, para cortar antes las generaciones desbocadas.
3. Corregir primero la implementación con más tests fallando, en lugar de un test cada vez.
4. Normalizar `||`, `&&` y `!` a `or`, `and` y `not` en las condiciones de las reglas.

## Interpretación

Los cuatro problemas salieron de la traza de esa ejecución:

- **Demasiados tests y respuestas desbocadas.** El modelo de código escribió 59 tests (36 en un solo módulo) y 22 respuestas se cortaron por longitud. Esas respuestas consumieron la mayor parte del tiempo. Con menos tests por función, las respuestas son más cortas y el ciclo de corrección tiene un objetivo abarcable.
- **Corrección poco eficiente.** Cada vuelta arreglaba un test, pero muchos fallos tenían la misma causa: 8 tests fallaban por el mismo `ValueError` en una función. Los fallos se agrupan por la función que prueban y se ataca primero el grupo con más fallos. El LLM ve también los otros fallos del grupo, para que entienda que el problema es común.
- **Sintaxis de otro lenguaje.** Una regla usó `||` y no se pudo crear. Es un defecto mecánico que el motor normaliza ([ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md)).

**Suposición:** límite de 1024 tokens para el rol `codigo` (antes, 2048 para todos). Una función o tres métodos de test caben de sobra en ese límite. Es configurable por rol en `domain.json`.

## Historias de usuario

### H010.1 — Pocos tests por función

Como **usuario**, quiero que cada función tenga como máximo 3 tests, para que el modelo pequeño no se desborde y la corrección sea abarcable.

- [x] Las instrucciones piden como máximo 3 métodos.
- [x] Si llegan más, `insertar_test` se queda con los 3 primeros y lo registra en `normalizaciones`.

### H010.2 — Límite de longitud por rol

Como **usuario**, quiero fijar la longitud máxima de respuesta de cada rol de modelo, para cortar antes las generaciones desbocadas del modelo de código.

- [x] `domain.json` admite `"max_tokens": {"rol": n}`, y la CLI y el script de comparación lo respetan.
- [x] En `dev_python`, el rol `codigo` usa 1024.

### H010.3 — Corregir primero lo que más falla

Como **usuario**, quiero que la corrección ataque primero la función con más tests fallando y que el LLM vea los fallos relacionados, para arreglar varios tests con un solo cambio.

- [x] Los fallos se agrupan por función probada (desde la traza o por el código del test).
- [x] Se elige el grupo menos intentado y, a igualdad, el más numeroso.
- [x] El LLM recibe hasta 3 fallos más del mismo grupo.

### H010.4 — Condiciones con sintaxis de otros lenguajes

Como **LLM pequeño**, quiero que `||`, `&&`, `!`, `===` y `!==` se acepten en las condiciones de las reglas, para no perder intentos en sintaxis.

- [x] `construir_celula_regla` los normaliza a `or`, `and`, `not`, `==` y `!=`, y lo registra.

### H010.5 — Nueva ejecución real

Como **usuario**, quiero ver en la Terminal la ejecución con las mejoras y compararla con la anterior.

- [x] Ejecución en la Terminal con `--trace` y tabla comparativa.

#### Resultado (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, sin caché)

| Métrica | Antes (H009) | Con H010 |
|---|---|---|
| Tiempo | 1071 s (18 min) | **88 s** |
| Llamadas al LLM | 60 | 27 |
| Respuestas inválidas | 22 | **0** |
| Propuestas rechazadas | 15 | 1 |
| Funciones con tests / implementadas | 9/11 / 10/11 | **9/9 / 9/9** |
| Tests en verde | 30/59 | 15/27 |
| Reglas de negocio | 2 de 3 | **3 de 3** |
| Errores registrados | 7 | **0** |

Quedan dos problemas, vistos en la traza:

- El ciclo de corrección se detuvo por atasco tras 4 vueltas, aunque cada vuelta atacaba una función distinta. El detector solo mira la firma de los fallos y no tiene en cuenta que quedaban grupos sin intentar.
- Fallos mecánicos: `assertEqual` con decimales (`0.15000000000000002 != 0.15`), y tests e implementación que no coinciden en si un descuento es un porcentaje o un importe.

## Trazabilidad

- [ADR 0015](../adr/0015-acotar-salidas-y-priorizar-correcciones.md), [ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md).
