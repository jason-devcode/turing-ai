# H004 — Red que escribe código Python y crea proyectos

- **Estado:** En curso
- **Fecha:** 2026-12-01
- **Aclarada por:** [H005](H005-contexto-retroalimentado-y-bloques-anclados.md)

## Dictado

> Ahora lo que quiero es hacer una red de celulas o un dominio para que el LLM escriba codigo python, que yo le pase el contexto y a traves de la red de reglas sepa trabajar sin trabarse o sepa iterar sobre el codigo y solo lo necesario del codigo, que pueda crear carpetas y proyectos el mismo con el contexto que le doy y que incluso pueda para ese dominio de ese proyecto crear su propia red de celulas de logica de negocio

## Interpretación

Un dominio (`dev_python`) cuya red guía a un LLM para construir un proyecto Python a partir de un contexto que da el usuario.

- **"Sin trabarse":** la red decide los pasos, cada paso tiene límites y existe detección de atasco. El motor necesita **iteración acotada** (`loop`, `foreach`), que hasta ahora no tenía ([ADR 0006](../adr/0006-iteracion-loop-y-foreach.md)).
- **"Iterar sobre el código y solo lo necesario":** el LLM lee y modifica un bloque concreto (una función), no ficheros enteros ([ADR 0007](../adr/0007-bloques-anclados.md)).
- **"Crear carpetas y proyectos":** herramientas con efectos (escribir y ejecutar), limitadas al directorio del proyecto y sujetas a permisos ([ADR 0008](../adr/0008-acciones-con-efectos-y-permisos.md)).
- **"Crear su propia red de células de lógica de negocio":** el proyecto generado incluye un dominio de BrainContext con sus reglas de negocio ([ADR 0011](../adr/0011-generacion-de-redes-de-celulas.md)).

**Suposiciones** (no se especificaron):

- Los proyectos generados usan solo la biblioteca estándar y tests con `unittest`.
- Los tests del proyecto generado se ejecutan en un subproceso local con límite de tiempo (opción recomendada; no se eligió otra).
- El modelo por defecto es `qwen2.5-coder:7b`, ya instalado en Ollama.

## Historias de usuario

### H004.1 — Construir un proyecto a partir de un contexto

Como **usuario**, quiero pasar un documento de requisitos y que la red construya un proyecto Python, para obtener un sistema sin escribirlo yo.

- [ ] `python -m braincontext domains/dev_python --set contexto.texto=@requisitos.md` crea el proyecto en el directorio de trabajo.
- [ ] El proyecto tiene paquete, módulos y tests.

### H004.2 — Crear carpetas y ficheros

Como **usuario**, quiero que la red cree por sí misma la estructura del proyecto, para no prepararla a mano.

- [ ] La estructura se crea de forma determinista a partir del plan.
- [ ] Nada se escribe fuera del directorio del proyecto.

### H004.3 — Iterar sin atascarse

Como **usuario**, quiero que la red corrija el código hasta que pasen los tests, o pare con un informe, para que nunca se quede bloqueada.

- [ ] El ciclo de corrección tiene un máximo de vueltas.
- [ ] Si el mismo fallo se repite, la red lo detecta como atasco y termina con un informe de lo que falta.

### H004.4 — Tocar solo lo necesario

Como **usuario**, quiero que cada modificación afecte solo al bloque de código necesario, para que el LLM no reescriba ni rompa el resto.

- [ ] Implementación y correcciones se aplican por bloque (función o método).

### H004.5 — Red de negocio del proyecto generado

Como **usuario**, quiero que el proyecto generado tenga su propia red de células con las reglas de negocio, para poder evaluarlas con BrainContext.

- [ ] El proyecto incluye `brain/` con un dominio válido.
- [ ] `python -m braincontext <proyecto>/brain` se ejecuta y evalúa cada regla.

## Trazabilidad

- [PRD 0002](../prd/0002-constructor-de-sistemas-con-llms-pequenos.md); ADRs [0006](../adr/0006-iteracion-loop-y-foreach.md) a [0011](../adr/0011-generacion-de-redes-de-celulas.md).
