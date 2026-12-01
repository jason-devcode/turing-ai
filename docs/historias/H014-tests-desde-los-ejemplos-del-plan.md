# H014 — Tests generados desde los ejemplos del plan, sin LLM

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H013](H013-catalogo-de-funciones-entre-modulos.md)

## Dictado

> Sí, hazlo

Es la respuesta a esta propuesta, hecha tras la ejecución de H013 (12/21 tests en verde, con fallos semánticos en los que tests e implementación no coinciden):

> Generar los tests directamente de los ejemplos del plan, sin LLM. Los ejemplos ya tienen el formato `calcular_iva(100.0) -> 21.0`, así que el motor puede convertir cada uno en un `assertEqual` de forma determinista. Así, el plan pasa a ser la única fuente de verdad: los tests dejan de inventar valores esperados, el modelo de código solo tiene que implementar, y en la corrección deja de haber dudas sobre si hay que corregir el test o la implementación.

### Aclaración posterior

> No porque si no entonces tendria que yo mismo escribir los tests, el objetivo es que en algun punto yo le pase todo en lenguaje de negocio, cree el plan y comience a implementar

Respuesta: los ejemplos no los escribe el usuario. Los genera el **modelo general** al hacer el plan, a partir del contexto en lenguaje de negocio. El usuario solo aporta ese contexto; el plan, los ejemplos, los tests y la implementación se generan solos. El objetivo del usuario se mantiene (entrada solo en lenguaje de negocio). Tras la aclaración, el usuario confirmó: *"Sí, continúa"*.

## Interpretación

Hasta ahora había **dos fuentes de verdad** que podían contradecirse: el LLM escribía los tests (con sus valores esperados) y otra llamada del LLM escribía la implementación. Los fallos restantes venían de esa contradicción, y el modelo de 3B no sabía cuál de las dos corregir.

A partir de ahora ([ADR 0019](../adr/0019-tests-desde-los-ejemplos-del-plan.md)):

1. **El plan es la única fuente de verdad.** Sus ejemplos (`llamada -> resultado`) definen el comportamiento esperado. `validar_plan` los analiza de forma determinista: la llamada debe ser a la propia función, con argumentos literales y en número compatible con la firma, y el resultado debe ser un valor literal o una excepción (`-> ValueError`). Los ejemplos inválidos se descartan (queda registrado) y una función sin ningún ejemplo válido es un error con un mensaje concreto.
2. **Los tests se generan sin LLM**: un método `test_<función>_ejemplo_<n>` por ejemplo, con `assertEqual`, `assertAlmostEqual` (decimales) o `assertRaises` (excepciones).
3. **Esos tests no se corrigen.** Si fallan, se corrige la implementación. Una corrección del LLM que intente modificar un test del plan se rechaza con un error concreto.
4. **El LLM solo escribe tests si una función no tiene ejemplos válidos** (por ejemplo, si el plan llegó con ejemplos en texto libre).

**Suposición:** si un ejemplo del propio plan es incorrecto (por ejemplo, una cuenta mal hecha por el modelo general), la implementación no podrá cumplirlo y el ciclo de corrección acabará por atasco. Revisar la coherencia de los ejemplos con las reglas de negocio queda como mejora futura.

## Historias de usuario

### H014.1 — Ejemplos verificables en el plan

Como **usuario**, quiero que los ejemplos del plan sean llamadas concretas con su resultado, para poder convertirlos en tests sin interpretación.

- [x] Las instrucciones del plan piden el formato `nombre(argumentos literales) -> resultado` y `-> NombreDeExcepcion` para errores.
- [x] `validar_plan` analiza cada ejemplo, normaliza separadores (`→`, `=>`), descarta los inválidos (registrado) y exige al menos uno válido por función.

### H014.2 — Tests sin LLM

Como **usuario**, quiero que los tests salgan de los ejemplos del plan, para que tests e implementación compartan una única verdad.

- [x] Herramienta `tests_desde_ejemplos`: un método de test por ejemplo, insertado en la clase de test del módulo.
- [x] El LLM solo escribe tests para las funciones sin ejemplos válidos.

### H014.3 — Los tests del plan no se tocan

Como **usuario**, quiero que la corrección no pueda cambiar los tests que salen del plan, para que el sistema converja hacia la especificación y no al revés.

- [x] `aplicar_correccion` rechaza modificar un `test_*_ejemplo_<n>`.
- [x] La instrucción de `reparar` lo explica.

### H014.4 — Nueva ejecución real

- [x] Ejecución en la Terminal con `--trace` y comparación con H013.

#### Resultado (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, sin caché)

| Métrica | H013 | H014 |
|---|---|---|
| Tests en verde | 12/21 (57 %) | **7/20 (35 %)** |
| Llamadas al LLM | 28 | 33 |
| Errores del motor | 0 | 0 |

**El resultado empeora, y la causa está clara en el plan:** el modelo general de 3B **calcula mal los resultados de sus propios ejemplos**. Por ejemplo, `calcular_iva(100.0, 5.0) -> 21.0`, cuando según su propia descripción («IVA sobre el subtotal descontado») son 19.95, y `calcular_precio_final(100.0, 5.0) -> 121.00`. En varios de esos casos **la implementación era correcta y el test del plan estaba mal**, y como los tests del plan no se pueden modificar, la corrección no podía converger.

Se cumple el riesgo anotado en el ADR 0019: convertir el plan en la única fuente de verdad propaga sus errores aritméticos. **Decisión del usuario:** «Ejemplos como fórmulas» → [H015](H015-ejemplos-como-formulas.md). La propuesta es que el LLM escriba el resultado como una **fórmula** (`calcular_iva(100.0, 5.0) -> (100.0 - 5.0) * 0.21`) y que el motor la calcule.

## Trazabilidad

- [ADR 0019](../adr/0019-tests-desde-los-ejemplos-del-plan.md), [ADR 0010](../adr/0010-construccion-guiada-por-tests.md), [ADR 0002](../adr/0002-el-llm-propone-el-motor-decide.md).
