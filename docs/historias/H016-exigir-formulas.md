# H016 — Exigir fórmulas en los resultados numéricos de los ejemplos

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H015](H015-ejemplos-como-formulas.md)

## Dictado

> Exigir fórmulas

Es la respuesta a esta propuesta, hecha tras la ejecución de H015, en la que el modelo general solo escribió fórmulas en 1 de 6 funciones:

> Si el resultado de una función numérica es un número escrito a mano, se rechaza con un error concreto y el modelo reintenta. Se aceptarían como literales `0` y los valores que coinciden con un argumento. Tras 3 intentos sigue existiendo la alternativa.

## Interpretación

La instrucción de escribir fórmulas no basta: el modelo de 3B la ignora casi siempre. Pasa de ser una recomendación a ser una **regla validada por el motor** ([ADR 0022](../adr/0022-exigir-formulas.md)).

- Se aplica a las funciones cuya firma devuelve un **decimal** (`float` o `Decimal`): importes, porcentajes, tasas. Es donde están los errores aritméticos.
- **No se aplica** a enteros (conteos o unidades, donde un literal es natural), a booleanos, a textos ni a excepciones.
- Un resultado decimal literal se acepta solo si es `0` o coincide con alguno de los argumentos numéricos de la llamada (por ejemplo, un caso sin descuento que devuelve el mismo importe).
- El error indica qué ejemplo y cómo reescribirlo, para que el reintento de esa función lo corrija.
- Si tras 3 intentos no hay ningún ejemplo válido, sigue la alternativa de tests escritos por el LLM.

## Historias de usuario

### H016.1 — Resultados decimales como fórmula

Como **usuario**, quiero que los resultados decimales de los ejemplos sean siempre fórmulas calculadas por el motor, para que los tests no hereden errores aritméticos.

- [x] `validar_ejemplos` rechaza los resultados decimales literales (salvo 0 o un argumento) en funciones que devuelven `float` o `Decimal`.
- [x] El error muestra el ejemplo y un ejemplo de fórmula.
- [x] Las instrucciones de `escribir_ejemplos` lo presentan como obligatorio.

### H016.2 — Nueva ejecución real

- [x] Ejecución en la Terminal con `--trace` y comparación con H015.

#### Resultados (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, sin caché)

| Ejecución | Fórmulas | Tests en verde |
|---|---|---|
| H015 (fórmula recomendada) | 1 de 6 funciones | 11/18 (61 %) |
| H016, 1.ª (fórmula obligatoria) | casi todas, pero **copiadas del ejemplo de las instrucciones**: `(100.0 - 5.0) * 0.21` en `calcular_subtotal` | 10/25 (40 %) |
| H016, 2.ª (ejemplo de otro dominio + la fórmula debe usar los números de la llamada) | todas, usando los argumentos | 8/20 (40 %) |

Mejoras añadidas durante la historia: el ejemplo de las instrucciones es de otro dominio (`area_rectangulo(3.0, 4.0) -> 3.0 * 4.0`), y una fórmula que no usa ningún número de su propia llamada se rechaza.

**Conclusión:** la aritmética ya no falla, pero **la semántica de los ejemplos sí**. El modelo general de 3B escribe fórmulas que no corresponden a la función: aplica un descuento en `calcular_subtotal` (`(10 + 20) * (1 - 0.1)`) o devuelve el precio con IVA en `calcular_iva`. En esos casos, **la implementación del modelo de código era la correcta** (suma de precios, importe del IVA) y el test del plan la bloquea. Con un modelo general de 3B, hacer de sus ejemplos la única verdad pone como juez al modelo que peor razona la semántica.

Además, el plan cambia mucho entre ejecuciones (de 6 a 11 funciones), así que comparar una sola ejecución de cada estrategia tiene mucho ruido.

## Trazabilidad

- [ADR 0022](../adr/0022-exigir-formulas.md), [ADR 0020](../adr/0020-ejemplos-como-formulas.md), [ADR 0021](../adr/0021-ejemplos-por-funcion.md).
