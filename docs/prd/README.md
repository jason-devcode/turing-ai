# PRDs (Product Requirements Documents)

Cada PRD describe **qué** se quiere conseguir y **por qué**: problema, objetivos, alcance y criterios de aceptación. El **cómo** se decide en los [ADRs](../adr/README.md).

## Convenciones

- Un fichero por PRD: `NNNN-titulo-en-kebab-case.md`, numeración correlativa.
- Estados: `Borrador` → `Aprobado` → `Implementado` (o `Descartado`).
- Un PRD aprobado no se reescribe: si cambia el alcance, se crea uno nuevo que lo sustituya y se enlazan.

## Índice

| Nº | Título | Estado |
|----|--------|--------|
| [0001](0001-red-de-celulas-deterministas.md) | Red de células contextuales deterministas | Implementado |
| [0002](0002-constructor-de-sistemas-con-llms-pequenos.md) | Constructor de sistemas con LLMs pequeños | Aprobado |

Los requisitos de los que nacen los PRDs, tal como se dictaron, están en [`docs/historias/`](../historias/README.md).
