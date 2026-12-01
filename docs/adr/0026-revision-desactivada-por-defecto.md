# ADR 0026 — Revisión del plan desactivada por defecto

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H020](../historias/H020-revisar-el-plan.md). Modifica el valor por defecto del [ADR 0025](0025-revision-del-plan.md); el mecanismo se mantiene.

## Contexto

Medición por pares con `medir_estrategias.py --comparar-revision` (red completa, 3 repeticiones con las semillas 43, 44 y 45, `qwen2.5:3b` + `qwen2.5-coder:3b`):

| Variante | Tests en verde (media) | Desv. | Tiempo medio |
|---|---|---|---|
| Sin revisión | **80,1 %** | 1,6 | **122 s** |
| Con revisión | 77,8 % | 15,7 | 181 s |

- La primera medición con revisión dio un 0 %. Había un fallo: el plan inválido de la última replanificación sustituía al último válido, así que la revisión acababa bloqueando la construcción. Está corregido con `recuperar_plan`.
- Aun así, en las 3 repeticiones el revisor de 3B dio entre 5 y 9 problemas por plan, la mayoría falsos positivos (por ejemplo, que `calcular_subtotal` necesita los descuentos). Las replanificaciones salieron inválidas y siempre se construyó con el plan recuperado, nunca con uno mejorado por la revisión.

## Decisión

- `estrategia.revision` pasa a ser `no` por defecto.
- El mecanismo del ADR 0025 (revisión por función, realimentación al planificador y recuperación del último plan válido) se mantiene disponible con `--set estrategia.revision=si`, para probarlo con un revisor más capaz o con otro prompt.

## Consecuencias

- La construcción por defecto vuelve a planificar en un solo intento cuando el plan es válido (más rápida).
- La recuperación del último plan válido protege igualmente a cualquier variante que replanifique.
