# ADR 0001 — Registrar decisiones de arquitectura con ADRs

- **Estado:** Aceptado
- **Fecha:** 2026-12-01

## Contexto

El proyecto va a cambiar de modelo (de "el LLM lo decide todo" a "el motor decide"). Sin un registro, el motivo de cada decisión se pierde y se vuelve a discutir.

## Decisión

Las decisiones de arquitectura se documentan como ADRs en `docs/adr/`, y los requisitos de producto como PRDs en `docs/prd/`. Un ADR aceptado es inmutable; los cambios se hacen con ADRs nuevos que lo sustituyen.

## Alternativas consideradas

- **Solo README:** mezcla el "cómo usar" con el "por qué se diseñó así" y no guarda el histórico.
- **Mensajes de commit:** difíciles de encontrar y no recogen alternativas descartadas.

## Consecuencias

- Cada cambio de diseño relevante requiere escribir un ADR corto.
- El README describe el estado actual y enlaza a PRDs/ADRs para el porqué.
