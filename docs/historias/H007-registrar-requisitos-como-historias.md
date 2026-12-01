# H007 — Registrar los requisitos dictados como historias

- **Estado:** Hecha
- **Fecha:** 2026-12-01

## Dictado

> Y en una carpeta docs escribe los requisitos en documentos tal como te los voy dictando y como los interpretas, es decir las historias

## Interpretación

Cada requisito dictado se guarda en `docs/historias/`, con el texto literal y su interpretación como historias de usuario. Así queda trazabilidad desde lo que se pidió hasta los PRDs, los ADRs y el código, y se puede comprobar si la interpretación fue correcta.

Se registran también, a posteriori, los requisitos dictados antes de esta petición (H001 a H006).

## Historias de usuario

### H007.1 — Registro literal de lo dictado

Como **responsable del proyecto**, quiero ver mis requisitos tal como los dicté, para comprobar que no se han reinterpretado sin darme cuenta.

- [x] Cada historia incluye el dictado literal, sin corregir.

### H007.2 — Interpretación revisable

Como **responsable del proyecto**, quiero leer cómo se interpretó cada requisito, con las suposiciones explícitas, para corregir malentendidos.

- [x] Cada historia incluye una interpretación, sus suposiciones y criterios de aceptación verificables.
- [x] Cada historia enlaza a los PRDs, ADRs y código que la implementan.

### H007.3 — Mantener el registro al día

Como **responsable del proyecto**, quiero que cada requisito nuevo genere su historia, para que el registro esté siempre completo.

- [x] Convención documentada en [`README.md`](README.md): un fichero por dictado y el dictado nunca se edita.
