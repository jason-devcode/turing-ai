# ADR 0032 — Las fórmulas del plan se verifican contra sus ejemplos (los ejemplos mandan)

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H022](../historias/H022-parches-frente-a-soluciones.md) (núcleo verificado), [ADR 0028](0028-formula-en-el-plan.md) (fórmula en el plan), [H025](../historias/H025-peldanos-de-aplicacion.md)

## Contexto

Al volver a medir los peldaños tras los ADR 0030 y 0031, el peldaño 4 baja del 100 % al 71,4 %, y falla igual en las 3 repeticiones. Los tests y la implementación están bien hechos; lo que está mal es **el plan**, que se contradice a sí mismo:

- fórmula de `calcular_total_linea`: `round(calcular_precio_con_iva(precio_unitario_sin_iva) * cantidad, 2)`, que aplica el IVA a una unidad y después multiplica;
- ejemplo de la misma función, tomado del contexto: `calcular_total_linea(2.50, 4) -> 12.1`. La fórmula da 12,08.

La implementación sigue la fórmula y los tests siguen el ejemplo, así que el ciclo de corrección se atasca. Antes del ADR 0030, la fórmula salía bien en las 3 repeticiones. Ha bastado cambiar el texto del prompt del planificador para que un modelo de 4B cambie la fórmula. Ajustar el prompt hasta que vuelva a salir bien sería un parche frágil.

## Decisión

`validar_plan` comprueba cada fórmula contra los ejemplos de su función, de forma determinista y antes de crear ningún fichero:

1. Por cada ejemplo `f(args) -> resultado` con argumentos y resultado literales, se evalúa la fórmula con esos argumentos. La fórmula ya ha pasado `_validar_formula` (sin atributos, lambdas ni comprensiones, y solo con parámetros, funciones del plan y funciones básicas), así que se evalúa en un espacio de nombres cerrado. Las llamadas a otras funciones del plan se evalúan con sus propias fórmulas, recursivamente y sin ciclos.
2. Si el resultado no coincide (con tolerancia de medio céntimo para decimales), **la fórmula se descarta** y queda registrado en las normalizaciones del plan: «fórmula descartada: '…' da 12.08 para calcular_total_linea(2.5, 4), pero su ejemplo dice 12.1». **Los ejemplos mandan**: vienen del contexto del usuario y los tests ya se escriben a partir de ellos, así que queda una sola fuente de verdad. La fórmula era opcional desde el ADR 0028, y ya se descartaban igual las que usan construcciones no permitidas.
3. Los ejemplos que no se pueden evaluar (de excepciones, de funciones de entrada y salida o que dependen de una función sin fórmula) no se comprueban. Nunca se descarta nada por algo que no se ha podido verificar.

### Probado antes de integrarlo (en una copia aislada)

| Variante | Resultado |
|---|---|
| Detección | Marca la fórmula contradictoria en los 3 planes malos del peldaño 4, acepta los 3 buenos de antes y no da ningún falso positivo en los 74 planes registrados de los demás peldaños. |
| A. Devolver el error al planificador (la propuesta inicial) | **Descartada.** Con las 3 semillas, `qwen3:4b` repite la misma fórmula en los 3 intentos: el plan se bloquea y el peldaño 4 bajaría a 0 %. Como con el modelo de código, a temperatura 0 un mensaje de error no cambia la interpretación del modelo. |
| B. Descartar la fórmula (los ejemplos mandan) | **Peldaño 4 al 100 % en las 3 repeticiones** (antes 71,4 %), en unos 49 s (antes 107–140 s). |

## Alternativas consideradas

- **Ajustar el prompt del planificador:** frágil; cualquier cambio de texto o de modelo lo vuelve a romper.
- **Que el ciclo de corrección decida quién tiene razón:** ya se intentó (H015–H017); con dos fuentes de verdad contradictorias, se atasca.
- **Devolver el error al planificador:** probado (variante A); el modelo no cambia la fórmula.

## Consecuencias

- La semántica se verifica donde se decide (el plan), antes de escribir código. Es la capa 1 de la propuesta de H022.
- Cubre toda la clase de errores «la fórmula contradice el ejemplo», para cualquier modelo y cualquier redacción del prompt.
- No cuesta llamadas al LLM: la contradicción se resuelve en el motor.
- Si el ejemplo estuviera mal y la fórmula bien, el sistema queda coherente con el ejemplo; por eso los ejemplos deben salir del contexto del usuario, que es su fuente de verdad (H025: escenarios de uso).
