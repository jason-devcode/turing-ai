# ADR 0033 — Los escenarios de uso del contexto son tests de aceptación protegidos

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H025](../historias/H025-peldanos-de-aplicacion.md) (peldaños 6–8), [H022](../historias/H022-parches-frente-a-soluciones.md) (dos fuentes de verdad), [ADR 0019](0019-tests-desde-los-ejemplos-del-plan.md) (tests del plan protegidos), [ADR 0032](0032-formulas-verificadas-contra-ejemplos.md)

## Contexto

En el peldaño 6 la medición dio 100 %, pero `agregar_producto` modificaba el inventario recibido cuando el contexto pedía devolver uno nuevo. Ningún test lo detectaba porque todos los tests los escribe el modelo, y no siempre cubren todo el contrato. En el peldaño 7, el escenario del usuario («vendo 2 mesas y 1 silla: cobro 133,1 € y quedan 1 mesa y 3 sillas…») se comprobó a mano contra el código generado.

Los escenarios de uso que el usuario escribe en su contexto son la fuente de verdad: describen en lenguaje de negocio qué debe pasar. Hoy la red no los usa.

## Decisión

1. **Traducción, no invención.** Una célula del modelo general (`traducir_escenarios`, salida JSON) convierte cada escenario del contexto en pasos ejecutables. En una aplicación CLI ([ADR 0034](0034-arquetipo-cli.md)), cada paso es `{orden, salida, codigo_salida}` copiado del escenario, y el motor construye la llamada `main([...])`. (La primera versión traducía a llamadas a cualquier función del plan; con modelos de 4B mezclaba niveles y argumentos, y se retiró. Los escenarios a nivel de funciones quedan pendientes.)
2. **Anclaje al contexto (`validar_escenarios`, determinista).** Se rechaza la traducción, con el error concreto, si la orden, la salida o el código de salida de un paso **no aparecen en el contexto del usuario**, o si un paso no comprueba nada. El modelo puede traducir, pero no inventar qué se espera.
3. **Tests generados por el motor.** Con los pasos validados, el motor escribe `tests/test_escenarios.py` sin pasar por el modelo: un método `test_escenario_N` por escenario. La salida por consola se captura con `contextlib.redirect_stdout` y los tests se ejecutan en un directorio de trabajo temporal y aislado, así que los ficheros de datos que cree la aplicación (`tienda.json`) empiezan vacíos.
4. **Protegidos.** Como los tests de los ejemplos del plan ([ADR 0019](0019-tests-desde-los-ejemplos-del-plan.md)), el ciclo de corrección no puede modificar un `test_escenario_*`. Si falla, se corrige la implementación.
5. **Honestidad.** Si la traducción no es válida tras 3 intentos, los escenarios quedan como no comprobados y el resultado lo dice (`escenarios.sin_comprobar`), igual que las funciones sin tests. Si el contexto no tiene escenarios, la fase no hace nada.
6. **Orden:** la fase de escenarios va después de los tests por función y antes de implementar (tests primero), y solo en aplicaciones CLI.
7. **Guían la implementación:** quien implementa una función recibe los tests de aceptación que la ejercitan, y sus mensajes de fallo indican la diferencia exacta entre lo esperado y lo escrito.

## Alternativas consideradas

- **Que el usuario escriba los tests:** descartado desde el principio; el usuario escribe en lenguaje de negocio.
- **Que el modelo escriba los tests de aceptación como los demás:** serían otra vez tests del modelo, con el mismo riesgo de no cubrir o de inventar. El anclaje al contexto es lo que los convierte en fuente de verdad.
- **Comprobar los escenarios solo al final, fuera de la red:** detectaría el fallo pero no lo corregiría; como tests protegidos, entran en el ciclo de corrección.

## Consecuencias

- La medición pasa a incluir los escenarios del usuario: un 100 % ya no puede esconder un incumplimiento del contrato que el escenario describa.
- La calidad depende de que el contexto tenga escenarios con resultados explícitos. Los peldaños con forma de aplicación los incluyen.
- Si la traducción del modelo general es mala, el error vuelve a esa célula con un motivo concreto (por ejemplo, «133.0 no aparece en el contexto»); si no lo consigue, queda registrado.
