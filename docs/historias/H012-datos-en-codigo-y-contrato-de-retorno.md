# H012 — Quitar `datos` del código y explicitar qué devuelve cada función

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H011](H011-atasco-por-grupos-y-decimales.md)

## Dictado

> Aplica ambas

Es la respuesta a esta propuesta, hecha tras la ejecución de H011 (20/30 tests en verde):

1. **`datos` en el código (2 fallos):** aplicar también al corregir tests la normalización que ya se hace al insertarlos, y reescribir automáticamente las rutas `datos.…` cuando `datos` no sea una variable definida en el propio código.
2. **Semántica ambigua (8 fallos):** pedir en el plan que cada función diga explícitamente qué devuelve y en qué unidades, y validarlo.

## Interpretación

- **`datos`.** El prompt llama `datos` a las entradas del LLM, y el modelo de código lo copia como si fuera código: `datos.fn.calcular(...)`, `import datos`. Es un defecto mecánico ([ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md)). Una única función de normalización, aplicada a **todo** código que proponga el LLM (insertar tests, implementar y corregir), reescribe `datos.a.b.nombre` como `nombre` y elimina `import datos` / `from datos import …`, siempre que el propio código no defina `datos` (como parámetro, variable o import de otro módulo con ese alias).
- **Contrato de retorno.** Los fallos que quedan vienen de que tests e implementación interpretan de forma distinta lo que devuelve una función (por ejemplo, porcentaje frente a importe). El plan incluye para cada función un campo `devuelve`: qué devuelve y en qué unidades. Es el contrato que comparten tests e implementación ([ADR 0017](../adr/0017-contrato-de-retorno-en-el-plan.md)).

## Historias de usuario

### H012.1 — Nada de `datos` en el código generado

Como **usuario**, quiero que el código generado no haga referencia a `datos` (el nombre de las entradas del prompt), para que no falle por un nombre que no existe.

- [x] Una sola normalización, aplicada en `insertar_test`, `implementar_funcion` y `aplicar_correccion` (implementación y test).
- [x] No se toca `datos` si el propio código lo define.
- [x] Las normalizaciones aplicadas quedan registradas.

### H012.2 — Contrato de retorno explícito

Como **usuario**, quiero que el plan diga qué devuelve cada función y en qué unidades, para que tests e implementación se basen en el mismo contrato.

- [x] El esquema del plan incluye `devuelve` en cada función.
- [x] `validar_plan` exige `devuelve` y, si la función devuelve un número, que indique la unidad o escala (euros, porcentaje 0–100, fracción 0–1, unidades…), con un error concreto si falta.
- [x] El contrato llega al stub (docstring), a los tests y a las correcciones.

### H012.3 — Nueva ejecución real

- [x] Ejecución en la Terminal con `--trace` y comparación con H011.

#### Resultado (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, sin caché)

| Métrica | H011 | H012 |
|---|---|---|
| Tiempo | 99 s | 133 s |
| Funciones con tests / implementadas | 10/10 · 10/10 | 10/10 · 10/10 |
| Tests en verde | 20/30 (67 %) | **23/28 (82 %)** |
| Propuestas rechazadas | 1 | 0 |
| Respuestas inválidas / errores | 0 / 0 | 0 / 0 |
| Reglas de negocio | 3 de 3 | 3 de 3 |

Ya no hay fallos por `datos` ni por porcentaje frente a importe. Quedan 5 fallos con dos causas:

- **Funciones redefinidas dentro de otra (3 errores).** En `calcular_precio_pedido`, el modelo define dentro de la función copias locales de `calcular_descuento_pedido` y `calcular_iva` (después del `return`), en lugar de llamar a las del plan. Eso provoca `UnboundLocalError`. Ocurre porque el modelo no sabe en qué módulo está cada función del plan ni cómo importarla: el contexto solo le da las firmas de su propio módulo. Las 8 vueltas de corrección intentaron lo mismo sin éxito.
- **Lógica de cupones (2 fallos):** `25.0 != 15.0`.

## Trazabilidad

- [ADR 0017](../adr/0017-contrato-de-retorno-en-el-plan.md), [ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md).
