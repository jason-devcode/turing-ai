# H003 — Documentar el diseño (README, PRDs, ADRs) e implementarlo

- **Estado:** Hecha
- **Fecha:** 2026-12-01

## Dictado

> Bien entonces actualiza el README.md con esa idea, crea el directorio de PRDs y ADRs, y comencemos a implementarlo de esa forma

## Interpretación

Se aprueba el diseño de [H002](H002-red-de-celulas-determinista.md). Hay que dejarlo documentado: el README describe el estado actual, los PRDs el qué y el porqué, y los ADRs cada decisión de arquitectura. Después, implementarlo sustituyendo el motor anterior.

## Historias de usuario

### H003.1 — Documentación de diseño

Como **desarrollador del proyecto**, quiero PRDs y ADRs versionados junto al código, para conocer el porqué de cada decisión sin depender de la memoria de nadie.

- [x] `docs/prd/` y `docs/adr/` con índice, convenciones y plantilla.
- [x] PRD 0001 y ADRs 0001 a 0005.

### H003.2 — README al día

Como **usuario nuevo**, quiero que el README explique cómo funciona y cómo se usa el motor, para empezar sin leer el código.

- [x] README con principio de funcionamiento, ejemplos de células, uso de la CLI y estructura del proyecto.

### H003.3 — Implementación del diseño

Como **usuario**, quiero que el motor funcione según el diseño documentado, para tener redes deterministas.

- [x] Paquete `braincontext` con tests automáticos.
- [x] La auditoría de `config.py` se ejecuta sin LLM e informa de las dos reglas.

## Trazabilidad

- Commit `0eeddbb`.
