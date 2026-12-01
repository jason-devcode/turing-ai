# ADRs (Architecture Decision Records)

Cada ADR registra **una** decisión de arquitectura: el contexto, la decisión tomada, las alternativas descartadas y sus consecuencias.

## Convenciones

- Un fichero por decisión: `NNNN-titulo-en-kebab-case.md`, numeración correlativa. Plantilla: [`template.md`](template.md).
- Estados: `Propuesto` → `Aceptado` → (`Obsoleto` | `Sustituido por NNNN`).
- Un ADR aceptado no se edita salvo para cambiar su estado: si la decisión cambia, se escribe un ADR nuevo que lo sustituya.

## Índice

| Nº | Decisión | Estado |
|----|----------|--------|
| [0001](0001-registrar-decisiones-de-arquitectura.md) | Registrar decisiones de arquitectura con ADRs | Aceptado |
| [0002](0002-el-llm-propone-el-motor-decide.md) | El LLM propone, el motor decide | Aceptado |
| [0003](0003-estado-como-pizarra-de-facts.md) | Estado como pizarra de facts | Aceptado |
| [0004](0004-celulas-declarativas-y-dominios.md) | Células declarativas y dominios como paquetes | Aceptado |
| [0005](0005-llm-con-salida-por-esquema-y-cache.md) | LLM con salida por esquema, validación y caché | Aceptado |
