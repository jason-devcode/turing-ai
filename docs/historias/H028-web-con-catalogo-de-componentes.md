# H028 — Web con un catálogo de componentes Material 3 y reglas de experiencia de usuario

- **Estado:** Propuesta (no se toca código hasta terminar las mediciones de H026 y H027)
- **Fecha:** 2026-12-04
- **Nace de:** [H025](H025-peldanos-de-aplicacion.md) (peldaños 10 y 11: API HTTP y web)
- **Decisión técnica:** [ADR 0042](../adr/0042-catalogo-de-componentes-web.md)

## Dictado

> Para frontend no es necesario que sean diseños super complejos, pero que si sigan buenos principios UX para que se cumplan los flujos de negocio E2E que resuelven los problemas de negocio, que me recomiendas

> Mmm pero se limitaria bastante, creo que tendriamos que hacer un catalogo de componentes, me gustaria usar componentes tailwind para simplificar uso de estilos y escritura de codigo para el modelo, y que todo sean componentes de material 3 o basados en este mismo, que el uso sea lo mas simple para que el modelo pueda trabajar con ellos y darle guias o reglas de experiencia de usuario

> si apuntalo

## Interpretación

La web de los peldaños 10 y 11 no busca diseños complejos, sino **pantallas que sigan buenos principios de experiencia de usuario y permitan completar de principio a fin los flujos de negocio** del contexto (dar de alta un producto, vender, consultar el valor del almacén…).

Una hoja de estilos mínima se queda corta. Se construye un **catálogo de componentes** con estas condiciones:

- **Basado en Material 3:** colores por rol (`primary`, `surface`, `error`…), tipografía, formas y elevación de la especificación.
- **Estilos con Tailwind**, para simplificar los estilos y el código.
- **Lo más simple de usar para el modelo:** el modelo usa cada componente por su nombre y sus parámetros (`{{ boton("Guardar", variante="relleno") }}`), no escribe clases de Tailwind ni JavaScript.
- **Con guías y reglas de experiencia de usuario:** cada componente lleva una ficha (para qué sirve, parámetros, reglas y ejemplo). El modelo recibe solo las fichas de lo que usa, y el motor comprueba las reglas que se pueden comprobar de forma automática.

Se sigue el patrón de la CLI ([ADR 0036](../adr/0036-cli-con-despachador-y-una-funcion-por-orden.md)): el motor pone el esqueleto, el diseño y las comprobaciones, y el modelo combina piezas pequeñas ya verificadas.

**Flujos de principio a fin:** el contexto de negocio describe las pantallas y los recorridos del usuario en su lenguaje, como los escenarios de la CLI. Cada flujo se convierte en un test de aceptación protegido.

## Historias de usuario

- [ ] **H028.1** Catálogo de componentes Material 3 con Tailwind (macros de Jinja), construido y probado sin modelo.
- [ ] **H028.2** Ficha legible por máquina de cada componente (para qué sirve, parámetros, reglas de UX y ejemplo).
- [ ] **H028.3** Validación de las plantillas que escribe el modelo: solo componentes del catálogo, parámetros obligatorios y utilidades de distribución permitidas.
- [ ] **H028.4** Reglas de UX comprobadas por el motor sobre la página generada.
- [ ] **H028.5** Flujos de principio a fin del contexto como tests de aceptación (cliente de pruebas de FastAPI; Playwright solo donde haya interacción con HTMX).
- [ ] **H028.6** Peldaño 11 (web de la tienda) medido con el catálogo, 3 repeticiones.

## Suposiciones

- **El catálogo lo construimos nosotros**, no el modelo, y se versiona con BrainContext: es parte del motor, como el despachador de la CLI.
- **Tecnología:** se recomienda FastAPI. La decisión entre FastAPI y Flask sigue abierta en [H025](H025-peldanos-de-aplicacion.md), pero las macros de Jinja sirven con los dos.
- **Interacción sin JavaScript escrito por el modelo:** HTMX, con sus atributos dentro de los componentes.
- **Orden:** primero el peldaño 9; después, el catálogo (H028.1–H028.4), el peldaño 10 (API) y el 11 (web).

## Trazabilidad

- [H025](H025-peldanos-de-aplicacion.md) (peldaños 10 y 11), [H022](H022-parches-frente-a-soluciones.md) (capa 3, arquetipos), [ADR 0033](../adr/0033-escenarios-del-usuario-como-aceptacion.md) (escenarios como aceptación), [ADR 0036](../adr/0036-cli-con-despachador-y-una-funcion-por-orden.md).
