# H020 — Revisar el plan contra el contexto antes de construir

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** los resultados de [H019](H019-medicion-con-plan-fijo.md)

## Dictado

> Revisar el plan

Es la elección entre los dos siguientes pasos planteados tras la medición de H019:

> **Revisar el plan antes de construir** (lo que más impacto tendría): una célula que compare cada función con el contexto. Por ejemplo, comprobar que los parámetros de la firma cubren todo lo que la descripción necesita y que las unidades coinciden con las del contexto. Si encuentra fallos, se los devuelve al planificador.

## Interpretación

La medición de H019 mostró que el techo lo marca el plan. Con un plan incoherente (por ejemplo, `calcular_precio_final` sin los cupones que necesita, o el descuento por volumen sobre el subtotal cuando el contexto habla de unidades), ninguna estrategia de tests llega lejos. Se añade una **revisión semántica del plan** dentro de la fase de planificación ([ADR 0025](../adr/0025-revision-del-plan.md)):

1. Tras validar el plan (estructura), el **modelo general revisa función a función**. Recibe el contexto, la función (firma, descripción y contrato) y las firmas de las demás funciones, y responde con una lista de problemas, que puede estar vacía. Cada problema tiene un tipo cerrado:
   - `falta_parametro`: la función necesita un dato que no recibe;
   - `unidades`: las unidades o la base del cálculo no coinciden con el contexto;
   - `contradice_contexto`: la descripción contradice una regla del contexto;
   - `nombre_confuso`: el nombre no refleja lo que hace.
2. El motor acumula los problemas. Si hay alguno, el planificador vuelve a intentarlo recibiéndolos como entrada.
3. **La revisión aconseja, no bloquea.** Si tras los 3 intentos de la fase de plan sigue habiendo problemas de revisión, se construye con el último plan válido. Así, los falsos positivos de un revisor de 3B no pueden dejar la red sin proyecto.
4. **Se puede activar o desactivar** con el fact `estrategia.revision` (`si` por defecto, `no` para comparar).
5. **Medición:** `scripts/medir_estrategias.py --comparar-revision` ejecuta la red completa (el plan cambia en cada ejecución) con y sin revisión, con varias repeticiones.

**Suposición:** el revisor es el mismo modelo general de 3B que planifica. Puede dar falsos positivos o pasar por alto problemas; la medición dirá si compensa.

## Historias de usuario

### H020.1 — Revisión por función

Como **usuario**, quiero que cada función del plan se compare con el contexto antes de construir, para que no se implementen funciones a las que les faltan datos o que usan otras unidades.

- [x] Célula `revisar_funcion` (rol `lenguaje`) con una salida de problemas tipados.
- [x] Los problemas de todas las funciones se acumulan en `revision.problemas`.

### H020.2 — El planificador corrige con la revisión

- [x] `planificar` recibe `revision.problemas` y la fase de plan se repite mientras haya problemas (máx. 3 intentos en total).
- [x] Si se agotan los intentos, se construye con el último plan válido.

### H020.3 — Revisión desactivable y medible

- [x] Fact `estrategia.revision`: `si` (por defecto) o `no`.
- [x] `medir_estrategias.py --comparar-revision`: red completa con y sin revisión, N repeticiones.

### H020.4 — Medición real

- [x] Con y sin revisión, 3 repeticiones cada una.

#### Resultados (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, red completa, 3 repeticiones por pares)

| Rep. (semilla) | Sin revisión | Con revisión (1.ª medición) | Con revisión (tras corregir) |
|---|---|---|---|
| 1 (43) | 14/18 (78 %) | sin proyecto | 12/18 (67 %) |
| 2 (44) | 13/16 (81 %) | sin proyecto | 12/12 (100 %), plan recuperado de 4 funciones |
| 3 (45) | 13/16 (81 %) | sin proyecto | 12/18 (67 %) |
| **Media** | **80,1 %** · 122 s | 0 % | 77,8 % · 181 s |

- **Fallo encontrado y corregido:** en la primera medición, el plan inválido de la última replanificación sustituía al último válido, y la revisión acababa bloqueando la construcción (lo contrario del ADR 0025). Ahora `cerrar_revision` guarda `plan_valido` y `recuperar_plan` lo restaura.
- **El revisor de 3B da sobre todo falsos positivos** (5–9 problemas por plan) y las replanificaciones salen inválidas: siempre se acaba construyendo con el plan recuperado.
- **Decisión** ([ADR 0026](../adr/0026-revision-desactivada-por-defecto.md)): la revisión queda **desactivada por defecto** y sigue disponible con `--set estrategia.revision=si`.

## Trazabilidad

- [ADR 0025](../adr/0025-revision-del-plan.md), [ADR 0026](../adr/0026-revision-desactivada-por-defecto.md), [ADR 0024](../adr/0024-medicion-con-plan-fijo.md).
