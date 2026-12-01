# H001 — Una regla desaparece del resultado final

- **Estado:** Hecha
- **Fecha:** 2026-12-01

## Dictado

> El problema es que actualmente no es determinista y por ejemplo una de las celulas de reglas indica 2 reglas para el fichero de config.py pero siempre como resultado habla solo de una de las reglas no de las 2

## Interpretación

La red de auditoría de `config.py` evalúa dos reglas (`MAX_RETRIES == 3` y `TIMEOUT_SEC <= 15`), pero la conclusión final solo menciona una. Hay dos problemas distintos:

1. **Pérdida de información:** el estado era un único texto (`conclusion`) que cada célula sobrescribía, así que el veredicto de la primera regla se perdía al evaluar la segunda.
2. **No determinismo:** el LLM decidía la ruta y cuándo terminar, y dos ejecuciones iguales seguían caminos distintos.

## Historias de usuario

### H001.1 — Ver todas las reglas en el resultado

Como **usuario que audita un fichero**, quiero que el resultado final incluya el veredicto de **cada** regla evaluada, para no perder incumplimientos.

- [x] El informe del escenario `config.py` contiene una línea por regla.
- [x] Ninguna conclusión de una rama sobrescribe la de otra.

### H001.2 — Mismo resultado en cada ejecución

Como **usuario**, quiero que la misma red con los mismos datos dé siempre el mismo resultado, para poder confiar en él y automatizarlo.

- [x] Tres ejecuciones seguidas producen un informe idéntico (test `test_report_includes_both_rules_and_is_stable`).

## Trazabilidad

- Arreglo inicial (acumular veredictos): commit `a6b3ce6`.
- Solución de fondo: [H002](H002-red-de-celulas-determinista.md), [PRD 0001](../prd/0001-red-de-celulas-deterministas.md), [ADR 0003](../adr/0003-estado-como-pizarra-de-facts.md).
