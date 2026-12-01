# ADR 0025 — Revisión semántica del plan, función a función, que aconseja pero no bloquea

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H020](../historias/H020-revisar-el-plan.md). Amplía la fase de plan del [ADR 0010](0010-construccion-guiada-por-tests.md).

## Contexto

La medición con el plan fijo (H019) mostró que los errores de diseño del plan son comunes a todas las ejecuciones y que ninguna estrategia de tests los corrige: una función a la que le falta un parámetro que necesita, o unidades distintas de las del contexto. `validar_plan` solo comprueba la estructura (identificadores, firmas y contratos), no si el diseño tiene sentido para el negocio.

## Decisión

1. **Revisión dentro del bucle de plan.** En cada intento de `fase_plan`, si `validar_plan` da un plan válido y `estrategia.revision` es `si`, se ejecuta `revisar_plan`:
   - `foreach` función → `revisar_funcion` (rol `lenguaje`): recibe el contexto, la función (firma, descripción y `devuelve`) y las firmas de las demás funciones, y devuelve de 0 a 3 problemas de tipo `falta_parametro`, `unidades`, `contradice_contexto` o `nombre_confuso`, cada uno con su detalle;
   - la herramienta `registrar_revision` (determinista) añade los problemas a `revision.problemas` como `"función: tipo — detalle"`, descartando los que llegan sin detalle;
   - `revision.ok` es verdadero si no hay problemas.
2. **Realimentación.** El bucle de `fase_plan` repite mientras el plan no sea válido o la revisión tenga problemas, hasta 3 intentos. `planificar` recibe `plan.errores` y `revision.problemas`.
3. **La revisión aconseja, no bloquea.** La construcción solo depende de `plan.ok` (validez estructural). Si los intentos se agotan con problemas de revisión, se construye con el último plan válido y los problemas quedan en la traza.
4. **Desactivable:** `estrategia.revision` = `si` (por defecto) o `no`.

## Alternativas consideradas

- **Que la revisión corrija las firmas directamente:** un 3B reescribiendo firmas introduciría errores nuevos sin validar; es mejor que el planificador vuelva a planificar con la crítica.
- **Revisar el plan entero en una sola llamada:** demasiado contexto para un 3B; por función es una tarea pequeña.
- **Comprobaciones deterministas de cobertura de parámetros:** no hay forma fiable de saber, sin semántica, qué datos necesita una función.

## Consecuencias

- Más llamadas al modelo general (una por función e intento de plan).
- Los falsos positivos del revisor pueden provocar replanificaciones innecesarias, acotadas a 3 intentos.
- El efecto real se mide con `medir_estrategias.py --comparar-revision`.
