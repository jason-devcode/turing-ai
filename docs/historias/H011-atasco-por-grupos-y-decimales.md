# H011 — Detección de atasco por grupos y comparación de decimales

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H010](H010-acotar-salidas-y-priorizar-correcciones.md)

## Dictado

> Sí, aplícalas

Es la respuesta a esta propuesta, hecha tras la ejecución de H010 (88 s y 15/27 tests en verde):

1. El detector de atasco salta demasiado pronto: las 4 vueltas atacaron funciones distintas, pero como los fallos no cambiaban, paró aunque quedaban funciones sin intentar. Debe tener en cuenta los grupos que faltan por intentar y considerar atasco solo cuando ya se han probado todos sin avances.
2. Los decimales comparados con `assertEqual` (`0.15000000000000002 != 0.15`) se convierten automáticamente en `assertAlmostEqual`.

## Interpretación

- **Atasco.** Un bucle de corrección que rota entre funciones sí está avanzando mientras quede alguna función sin intentar, aunque los fallos todavía no cambien. El valor de progreso del bucle pasa a combinar la firma de los fallos con el número de grupos sin intentar. Solo cuando ese número llega a 0 y la firma no cambia durante `patience` vueltas se declara atasco ([ADR 0016](../adr/0016-atasco-por-grupos-sin-intentar.md)).
- **Decimales.** Es un defecto mecánico de los tests ([ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md)). Un `assertEqual` en el que algún argumento es un literal decimal (`0.15`, `-2.5`) se reescribe como `assertAlmostEqual(..., places=6)`. Con 6 decimales se absorbe el error de coma flotante sin ocultar errores reales de importes, que se redondean a 2 decimales.
- **Fuera de alcance:** la ambigüedad entre porcentaje e importe en los descuentos. Requiere que el plan explicite las unidades de cada función; se abordará aparte si el usuario lo pide.

## Historias de usuario

### H011.1 — No declarar atasco mientras quede algo por intentar

Como **usuario**, quiero que el ciclo de corrección pruebe todas las funciones que fallan antes de rendirse, para no dejar arreglos fáciles sin intentar.

- [x] `elegir_fallo` informa de cuántos grupos de fallos quedan sin intentar.
- [x] El progreso del bucle combina la firma de los fallos y los grupos sin intentar.

### H011.2 — Decimales en los tests

Como **usuario**, quiero que los tests no fallen por la representación de los decimales, para que la corrección se centre en errores reales.

- [x] `insertar_test` y las correcciones de tests convierten `assertEqual` con literales decimales en `assertAlmostEqual(..., places=6)` y lo registran.

### H011.3 — Nueva ejecución real

- [x] Ejecución en la Terminal con `--trace` y comparación con H010.

#### Resultado (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, sin caché)

| Métrica | H010 | H011 |
|---|---|---|
| Tiempo | 88 s | 99 s |
| Funciones con tests / implementadas | 9/9 · 9/9 | 10/10 · 10/10 |
| Tests en verde | 15/27 (56 %) | **20/30 (67 %)** |
| Vueltas de corrección | 4 (atasco prematuro) | 8 (sin atasco; llegó a `max_iter`) |
| Respuestas inválidas / errores | 0 / 0 | 0 / 0 |
| Reglas de negocio | 3 de 3 | 3 de 3 |

Ya no quedan fallos por decimales. Lo que queda:

- **`datos` en el código.** Al corregir tests, el modelo escribe `datos.…` (o `import datos`), copiando cómo se nombran sus entradas en el prompt. La normalización de `datos.fn.X(` solo se aplicaba al insertar tests, no al corregirlos. Causa 2 errores.
- **Semántica de negocio.** Tests e implementación no coinciden en qué devuelve cada función (porcentaje o importe, descuento o precio final). Nace de descripciones ambiguas en el plan. Causa 8 fallos.

## Trazabilidad

- [ADR 0016](../adr/0016-atasco-por-grupos-sin-intentar.md), [ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md).
