# ADR 0022 — Las fórmulas en resultados decimales son obligatorias

- **Estado:** Sustituido por [0023](0023-volver-a-tests-del-llm.md) como estrategia por defecto
- **Fecha:** 2026-12-01
- **Relacionado con:** [H016](../historias/H016-exigir-formulas.md). Endurece el [ADR 0020](0020-ejemplos-como-formulas.md).

## Contexto

En la ejecución de H015, el modelo general escribió fórmulas en solo 1 de las 6 funciones, a pesar de que las instrucciones lo pedían. En el resto escribió resultados calculados, con errores aritméticos (`calcular_iva(10.5) -> 2.15` en lugar de 2.205) que se convirtieron en tests imposibles de cumplir.

## Decisión

`validar_ejemplos` rechaza un ejemplo cuando:

- la firma de la función devuelve `float` o `Decimal`;
- el resultado es un número escrito como literal (no una fórmula);
- y ese número no es `0` ni coincide con ningún argumento numérico literal de la llamada.

El error es concreto: *"en 'calcular_iva(10.5) -> 2.15' el resultado es un número escrito a mano; escribe la fórmula con los números del ejemplo, por ejemplo calcular_iva(10.5) -> 10.5 * 0.21"*. El `loop` de la función reintenta con ese error, y si tras 3 intentos no hay ejemplos válidos se pasa a la alternativa (tests del LLM).

## Alternativas consideradas

- **Aplicarlo también a los enteros:** los conteos y las unidades se escriben de forma natural como literales, y en ellos los errores aritméticos son raros.
- **Aceptar los literales y calcular el resultado ejecutando la implementación:** convierte a la implementación en su propio oráculo.

## Consecuencias

- Más reintentos de ejemplos al principio, hasta que el modelo adopte la fórmula; cada reintento es una llamada corta.
- Algún caso legítimo con un resultado decimal constante (por ejemplo, una tarifa fija) tendrá que escribirse como fórmula trivial (`5.0 * 1`). Es un coste aceptable.
