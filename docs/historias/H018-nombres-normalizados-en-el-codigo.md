# H018 — Los nombres de funciones en el código siguen la normalización del plan

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H017](H017-volver-a-tests-del-llm.md)

## Dictado

> Sí, arréglalo

Es la respuesta a esta propuesta, hecha tras la ejecución de H017 (11/12 tests en verde, con una función sin tests):

> Sospecho que el modelo escribía el nombre con tilde (`calcular_subtotal_línea`), copiado del contexto. Si es así, se arreglaría normalizando también los nombres de función dentro del código de los tests.

## Interpretación

**Causa confirmada en la traza:** en los tres intentos, el modelo de código escribió `calcular_subtotal_línea(1.5, 50)`, mientras que el plan ya había normalizado el nombre a `calcular_subtotal_linea`. La validación rechazó los tests con razón ("los tests deben llamar a calcular_subtotal_linea(...)"), pero el modelo no veía la diferencia y la función se quedó sin tests.

Es un defecto mecánico ([ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md)). El mismo criterio de normalización del plan se aplica a los identificadores del código que propone el LLM: si un identificador no coincide con ningún nombre del plan, pero normalizado sí (`calcular_subtotal_línea` → `calcular_subtotal_linea`), se reescribe con el nombre del plan y queda registrado.

- Se aplica al insertar tests (`insertar_test`), al implementar (`implementar_funcion`) y al corregir (`aplicar_correccion`).
- Solo se tocan identificadores cuya forma normalizada es una función del plan; el resto del código no cambia.

## Historias de usuario

### H018.1 — Nombres del plan en el código

Como **usuario**, quiero que una tilde en el nombre de una función no deje a esa función sin tests ni rompa su implementación, para que la red no pierda trabajo por algo mecánico.

- [x] Normalización de identificadores hacia los nombres del plan en las tres herramientas que reciben código.
- [x] Registro de los cambios en `normalizaciones`.

### H018.2 — Nueva ejecución real

- [x] Ejecución en la Terminal con `--trace` y comparación con H017.

#### Resultado (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, sin caché)

- En esta ejecución el modelo no escribió nombres con tilde, así que la corrección no llegó a actuar. Está cubierta por tests automáticos.
- 7 de 7 funciones con tests y 7 de 7 implementadas, pero solo **8/21 tests en verde (38 %)**, frente al 92 % de H017 **con la misma estrategia**. Los fallos son de lógica: una variable `cupones` sin definir en `calcular_precio_final` tumba 6 tests, y otras funciones calculan los descuentos y el IVA sobre bases distintas a las de sus tests.
- **Conclusión:** con el plan cambiando en cada ejecución, el resultado de una estrategia oscila entre el 38 % y el 92 %. Una sola ejecución no sirve para comparar mejoras; hace falta medir con el plan fijo y varias repeticiones.

## Trazabilidad

- [ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md), [ADR 0023](../adr/0023-volver-a-tests-del-llm.md).
