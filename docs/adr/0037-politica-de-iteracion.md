# ADR 0037 — Política de iteración: primero lo protegido, presupuesto por test y cuarentena

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Relacionado con:** [H026](../historias/H026-diagnostico-peldano-8.md), [ADR 0033](0033-escenarios-del-usuario-como-aceptacion.md), [ADR 0035](0035-correcciones-como-ediciones.md)

## Contexto

La traza del peldaño 8 ([H026](../historias/H026-diagnostico-peldano-8.md)) muestra que el ciclo de corrección pierde la mitad de sus vueltas en un test escrito por el modelo que contradice el contrato de su propia función (`FileNotFoundError` cuando el contrato dice que devuelve `[]`): ninguna corrección se aplica y el test vuelve a salir una y otra vez. En otra ejecución, el mismo rechazo se repitió 4 veces seguidas sin detectarse como atasco.

## Decisión

1. **Prioridad:** si fallan tests protegidos (escenarios del usuario o ejemplos del plan), el ciclo los corrige antes que los tests escritos por el modelo. Son la fuente de verdad.
2. **Presupuesto por test:** cada test escrito por el modelo tiene 5 intentos de corrección (aplicados o rechazados), los que necesita la secuencia implementación, implementación, reimplementar, test, test ([ADR 0027](0027-reimplementar-desde-cero.md)). Agotados, queda **en cuarentena**: sale de la rotación y el resultado lo dice (`tests en cuarentena`), con su último error. Sigue contando como fallo en la medición: no se oculta.
3. **Los tests protegidos no entran en cuarentena:** son el contrato; si no se arreglan, el resultado lo dice como hasta ahora.
4. **Atasco por rechazo repetido:** si una corrección se rechaza con el mismo motivo que la anterior para el mismo test, cuenta como intento sin progreso y adelanta su presupuesto.

## Consecuencias

- Las vueltas se dedican a lo que el usuario pidió.
- Un test del modelo mal planteado no puede bloquear el ciclo; queda registrado para revisarlo.
