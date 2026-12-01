# H021 — Empezar por un sistema de una sola función e ir mejorando poco a poco

- **Estado:** En curso
- **Fecha:** 2026-12-01
- **Nace de:** las mediciones de [H019](H019-medicion-con-plan-fijo.md) y [H020](H020-revisar-el-plan.md)

## Dictado

> Hagamoslo con un sistema mas simple digamos una sola funcion y poco a poco lo vamos mejorando

## Interpretación

Hasta ahora todas las pruebas usaban el mismo contexto (calculadora de precios con descuentos, cupones, IVA y reglas), que genera planes de 5 a 11 funciones. Con tantas piezas, cuando algo falla es difícil saber en qué fase y por qué, y la variabilidad del plan añade mucho ruido.

Se cambia a un enfoque **incremental**: una escalera de contextos de complejidad creciente. Se empieza por el peldaño más bajo y solo se sube cuando ese peldaño funciona de forma fiable.

1. **Peldaño 1: una sola función.** Un contexto mínimo y sin ambigüedad (`ejemplos/n1_precio_con_iva.md`): calcular el precio con IVA, con redondeo y un error para precios negativos.
2. **Límite de funciones en el plan.** Para que el plan no se invente funciones de más, el fact `limites.funciones` (opcional) fija el máximo de funciones. `validar_plan` lo comprueba con un error concreto y el planificador lo recibe como entrada.
3. **Medición de cada peldaño** con `medir_estrategias.py --comparar-revision --revision no` (red completa, plan variable) y 3 repeticiones, para ver si funciona de forma estable y no por suerte.
4. **Criterio para subir de peldaño:** 3 de 3 ejecuciones con todos los tests en verde. Si no se cumple, se analiza la traza y se corrige la red en ese peldaño antes de subir.

**Peldaños siguientes** (provisionales, se ajustarán según lo que vaya fallando):

| Peldaño | Sistema |
|---|---|
| 1 | Una función: precio con IVA |
| 2 | Dos funciones independientes en un módulo |
| 3 | Dos funciones donde una usa a la otra |
| 4 | Dos módulos con una dependencia entre ellos |
| 5 | Reglas de negocio con varias condiciones (descuentos con tope) |
| 6 | El contexto completo de la calculadora de precios |

## Historias de usuario

### H021.1 — Contexto mínimo

Como **usuario**, quiero un contexto de una sola función, para ver con claridad cómo se comporta cada fase de la red.

- [x] `domains/dev_python/ejemplos/n1_precio_con_iva.md`.

### H021.2 — Plan acotado

Como **usuario**, quiero poder limitar el número de funciones del plan, para que un contexto simple produzca un sistema simple.

- [x] Fact `limites.funciones`; `validar_plan` lo comprueba y `planificar` lo recibe.
- [x] El script de medición admite `--set clave=valor` para pasar facts.

### H021.3 — Peldaño 1 medido

- [x] 3 repeticiones en la Terminal con `--set limites.funciones=1`; análisis de la traza.

#### Resultado del peldaño 1 (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`)

| Ejecución | Código | Red de negocio | Tiempo |
|---|---|---|---|
| 1.ª (3 repeticiones) | 3/3 con todos los tests en verde | **falla en las 3**: clave `precio_sin_iva` sin entidad, el modelo la repite y salta el detector de atasco | ~11 s |
| 2.ª, tras la corrección (3 repeticiones) | **3/3 con todos los tests en verde** | **válida en las 3** | ~10 s |

- **Corrección:** una clave de hecho sin entidad se normaliza a `entrada.<clave>` y se reescribe en la condición (solo en apariciones completas), según el ADR 0014.
- La implementación (`round(precio * 1.21, 2)` con `ValueError` si el precio es negativo), los tests y la regla generada (`not (entrada.precio_sin_iva < 0)`) son correctos.
- **Peldaño 1 superado**: cumple el criterio de 3/3 ejecuciones con todo en verde.

#### Resultado del peldaño 2 (2026-12-01): dos funciones independientes (`ejemplos/n2_iva_ida_y_vuelta.md`)

| Ejecución | Resultado | Tiempo |
|---|---|---|
| 1.ª (3 repeticiones) | 2/3 con 6/6 tests y red válida; **1/3 sin plan** | ~21 s |
| 2.ª, tras la corrección (3 repeticiones) | **3/3 con 6/6 tests y red válida** | ~18 s |

- **Fallo de la 1.ª ejecución:** el modelo separó el caso de error en funciones aparte (`calcular_con_iva_negativo`, que devuelve `None`), con 4 funciones para un límite de 2. Además, la realimentación era incompleta: las funciones con errores se descartaban antes de contar, así que en los intentos 2 y 3 el aviso del límite desaparecía y el modelo solo veía errores de `devuelve`.
- **Correcciones:** el límite se cuenta sobre todas las funciones propuestas y su error va el primero, con la indicación de tratar los casos de error dentro de la función; y si se supera el límite, las variantes por nombre (`base_sufijo`) se fusionan en su función base (ADR 0014).
- En la 2.ª tanda el modelo propuso 2 funciones a la primera, así que la fusión no llegó a actuar; está cubierta por tests automáticos.
- El código generado es correcto (`round(p * 1.21, 2)` y `round(p / 1.21, 2)`, con `ValueError` si el precio es negativo).
- **Peldaño 2 superado.**

#### Peldaño 3 (2026-12-01): una función usa a la otra (`ejemplos/n3_linea_con_iva.md`), en curso

| Ejecución | Rep. 1 | Rep. 2 | Rep. 3 | Media |
|---|---|---|---|---|
| 1.ª | 5/6: el test está mal y se corrigió la implementación 4 veces | **0/2: import circular** creado por una corrección | 5/6: la implementación está mal y se corrigió el test 8 veces | 55,5 % |
| 2.ª, tras las correcciones | 5/6 | 5/6 | 5/6 | **83,3 %** |

Correcciones aplicadas:

- **Imports seguros:** los imports que el código no usa se descartan, y los de funciones del plan de otros módulos se colocan dentro de la función. Así no pueden formar ciclos al importar; hay un test con dos módulos que se usan mutuamente.
- **Objetivo obligado:** tras 2 correcciones sin efecto de un mismo objetivo (implementación o test) para un test, se obliga a corregir el otro (`objetivo_obligado`).
- **Fallo de H018 corregido:** la normalización de nombres también reescribía palabras normales (`Total` → `total` en un docstring); ahora solo toca identificadores con caracteres no ASCII.

Estado: los imports circulares han desaparecido y el resultado es estable, pero **no se cumple el criterio** (3/3 en verde). En las 3 repeticiones el modelo de código implementa `con_iva(precio_unitario) × cantidad` (12,08) en lugar de `con_iva(precio_unitario × cantidad)` (12,10), aunque la descripción del plan lo dice literalmente. El reparador corrige el redondeo en lugar de la fórmula y, al obligarlo a cambiar de objetivo, modifica el test, que era correcto.

Siguiente intento (decisión del usuario: *"Reimplementa"*): cuando las correcciones de la implementación no tienen efecto, se reimplementa la función desde cero a partir del stub, sin ver el código anterior ([ADR 0027](../adr/0027-reimplementar-desde-cero.md)).

**Resultado de la reimplementación (3.ª ejecución):** 5/6 en las 3 repeticiones (83,3 %). La reimplementación se ejecutó en las tres, pero desde el stub el modelo vuelve a escribir `calcular_precio_con_iva(precio_unitario) * cantidad`. **La hipótesis del anclaje queda descartada**: el modelo de código de 3B no interpreta bien la frase «el precio con IVA de (precio unitario × cantidad)». La reimplementación se mantiene (cuesta una llamada por test atascado). La siguiente palanca está en cómo expresa el plan la especificación: cuando una función usa otra, escribir la llamada exacta como código.

Siguiente intento (decisión del usuario: *"Sí, pruébalo"*): el plan incluye para cada función una `formula` en código, validada por el motor y visible en el stub ([ADR 0028](../adr/0028-formula-en-el-plan.md)).

**Resultado con la fórmula en el plan:**

| Ejecución | Fórmulas | Resultado |
|---|---|---|
| 4.ª | correctas, pero con el formato de los ejemplos (`f(args) -> expr`): **descartadas** por sintaxis inválida | 3/3 con 6/6 (el plan, más simple, ya no incluía la frase confusa) |
| 5.ª, normalizando `f(args) -> expr` → `expr` | `calcular_precio_con_iva(precio_unitario_sin_iva * cantidad)` **en el plan y en el stub** en las 3 | **3/3 con 6/6 y red válida, ~19 s** |

- Normalización añadida: una fórmula escrita como `función(args) -> expresión` se queda con la expresión (ADR 0014).
- **Peldaño 3 superado** con la fórmula en el plan. En la 4.ª ejecución el 100 % se obtuvo sin fórmulas, así que no se puede atribuir solo a ellas. La fórmula reduce la ambigüedad que hizo fallar las ejecuciones 1 a 3, y ahora llega de forma fiable al stub.

## Trazabilidad

- [ADR 0024](../adr/0024-medicion-con-plan-fijo.md) (medición), [ADR 0023](../adr/0023-volver-a-tests-del-llm.md) (estrategia de tests).
