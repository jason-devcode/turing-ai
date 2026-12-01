# H015 — Resultados de los ejemplos del plan como fórmulas calculadas por el motor

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H014](H014-tests-desde-los-ejemplos-del-plan.md)

## Dictado

> Ejemplos como fórmulas

Es la elección entre estas dos opciones, planteadas tras la ejecución de H014 (7/20 tests en verde, porque el modelo general de 3B calculaba mal los resultados de sus ejemplos):

1. **Ejemplos como fórmulas:** el modelo general escribe `calcular_iva(100.0, 5.0) -> (100.0 - 5.0) * 0.21` y el motor calcula el resultado de forma segura.
2. Volver a los tests escritos por el LLM.

## Interpretación

Los modelos pequeños razonan mejor con fórmulas que haciendo cuentas. El modelo general sabe que el IVA es «(subtotal − descuento) × 0,21», pero se equivoca al multiplicar. Si escribe la fórmula, el motor hace la aritmética sin errores ([ADR 0020](../adr/0020-ejemplos-como-formulas.md)).

- El resultado de un ejemplo puede ser un **valor literal** (`True`, `'VERANO10'`, `[1, 2]`), una **excepción** (`ValueError`) o una **fórmula** con números, operadores (`+ - * / // %`), paréntesis, comparaciones y las funciones `round`, `min`, `max`, `abs` y `sum`.
- La fórmula se evalúa con el evaluador seguro de BrainContext, sin facts. Un nombre que no sea un número (por ejemplo, una variable) es un error concreto.
- El test generado incluye la fórmula como comentario (`# 19.95 = (100.0 - 5.0) * 0.21`), para que se vea de dónde sale el valor esperado.
- **Tolerancia:** un resultado decimal que sale de una fórmula se compara con 2 decimales (`places=2`), porque la implementación suele redondear importes a céntimos y la fórmula no. Los valores literales se siguen comparando con 6 decimales.

## Historias de usuario

### H015.1 — El LLM formula y el motor calcula

Como **usuario**, quiero que los resultados esperados del plan los calcule el motor a partir de fórmulas, para que los tests no hereden los errores aritméticos del modelo pequeño.

- [x] `parse_ejemplo` acepta fórmulas en el resultado y las evalúa con el evaluador seguro.
- [x] Una fórmula con nombres que no son números se rechaza con un error concreto.
- [x] El test generado incluye la fórmula como comentario y compara con 2 decimales.

### H015.2 — El plan pide fórmulas

Como **LLM pequeño que hace el plan**, quiero poder escribir el cálculo en lugar del resultado, para no equivocarme en la aritmética.

- [x] Las instrucciones del plan piden escribir los resultados numéricos como fórmula con los números del ejemplo.

### H015.3 — Nueva ejecución real

- [x] Ejecución en la Terminal con `--trace` y comparación con H013 y H014.

#### Resultado de la primera ejecución (2026-12-01)

No se obtuvo plan en 3 intentos, por dos motivos:

1. **Errores mecánicos** que hacían rechazar el plan entero: ids de reglas repetidos, dos módulos con el mismo nombre, y una función con los ejemplos truncados (`'calcular_descuento_cupon('`). Todos son normalizables ([ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md)).
2. **El modelo general no usó fórmulas** en ningún intento: siguió escribiendo resultados ya calculados, a menudo mal (`calcular_descuento_cupon('VERANO10') -> 2.10`). El prompt del plan pide demasiadas cosas a la vez para un 3B.

**Propuesta:** normalizar esos errores mecánicos y sacar los ejemplos del plan a una célula propia por función. Una llamada corta por función que reciba firma, descripción, contrato y reglas y devuelva 2–3 ejemplos con fórmula, reintentando solo esa función si algo falla.

> Sí, ambas

Decisión del usuario: se aplican las dos. ([ADR 0021](../adr/0021-ejemplos-por-funcion.md))

### H015.4 — Normalizar los errores mecánicos del plan

- [x] Los módulos con el mismo nombre se fusionan.
- [x] Los ids de reglas repetidos se eliminan; un id igual al nombre de una función se renombra a `regla_<id>`.

### H015.5 — Ejemplos en una célula propia por función

Como **LLM pequeño**, quiero escribir los ejemplos de una sola función cada vez, con su firma, su contrato y las reglas del contexto, para poder centrarme en hacer bien las fórmulas.

- [x] El plan ya no incluye ejemplos: solo diseño (módulos, firmas, `devuelve` y reglas).
- [x] Por cada función, la célula `escribir_ejemplos` (modelo general) devuelve de 1 a 3 ejemplos; `validar_ejemplos` los analiza y calcula las fórmulas, y si ninguno es válido, devuelve los errores para reintentar solo esa función (máx. 3).
- [x] Si tras los reintentos no hay ejemplos válidos, los tests de esa función los escribe el LLM (alternativa del ADR 0019).

#### Resultado con ejemplos por función (2026-12-01)

| Métrica | H013 (tests del LLM) | H014 (ejemplos en el plan) | H015 (ejemplos por función) |
|---|---|---|---|
| Plan | válido al 1.er intento | válido al 1.er intento | **válido al 1.er intento** |
| Tests en verde | 12/21 (57 %) | 7/20 (35 %) | **11/18 (61 %)** |
| Tiempo | 130 s | 115 s | **75 s** |
| Errores del motor | 0 | 0 | 0 |

- El plan, ahora más corto, salió válido al primer intento. Las normalizaciones (módulos y reglas) funcionaron.
- **El modelo general solo usó fórmulas en 1 de las 6 funciones.** En las demás escribió resultados ya calculados, y alguno mal (`calcular_iva(10.5) -> 2.15`, cuando son 2.205).
- En una función, el modelo escribió los ejemplos con el nombre del cupón como función (`VERANO10(100.0) -> 10.0`); a los 3 intentos se pasó a la alternativa (tests del LLM).
- Quedan fallos de **diseño del plan**: el descuento por volumen se definió sobre el subtotal, pero su descripción habla de unidades, y la implementación sigue una interpretación distinta a la de los ejemplos.

## Trazabilidad

- [ADR 0020](../adr/0020-ejemplos-como-formulas.md), [ADR 0019](../adr/0019-tests-desde-los-ejemplos-del-plan.md), [ADR 0002](../adr/0002-el-llm-propone-el-motor-decide.md).
