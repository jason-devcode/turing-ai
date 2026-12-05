# ADR 0042 — La web se escribe con un catálogo de componentes Material 3 (Tailwind) y reglas de UX comprobadas

- **Estado:** Propuesto
- **Fecha:** 2026-12-04
- **Relacionado con:** [H028](../historias/H028-web-con-catalogo-de-componentes.md), [H025](../historias/H025-peldanos-de-aplicacion.md) (peldaños 10 y 11), [ADR 0033](0033-escenarios-del-usuario-como-aceptacion.md), [ADR 0036](0036-cli-con-despachador-y-una-funcion-por-orden.md)

## Contexto

- El peldaño 11 pide una web que el personal no técnico use desde el navegador. Comprobar HTML, CSS y JavaScript de forma automática es más difícil que pasar tests de Python, y los modelos de 3–4B escriben mal un frontend en JavaScript con estado.
- La red ya funciona cuando el motor fija la estructura y el modelo escribe piezas pequeñas y comprobables. Ejemplo: en la CLI, el motor genera el despachador y el modelo implementa cada `orden_X` ([ADR 0036](0036-cli-con-despachador-y-una-funcion-por-orden.md)).
- El usuario quiere componentes basados en Material 3, con Tailwind, sencillos de usar para el modelo y con reglas de experiencia de usuario ([H028](../historias/H028-web-con-catalogo-de-componentes.md)).

## Decisión

1. **Catálogo de componentes como parte del motor.** Cada componente de Material 3 es una macro de Jinja con las clases de Tailwind dentro. El catálogo lo escribimos y probamos nosotros, sin modelo. Catálogo inicial:
   - **Estructura:** barra superior y navegación (lateral o cajón).
   - **Botones:** relleno, tonal, contorno, texto y FAB.
   - **Formularios:** campo de texto, selector, casilla e interruptor.
   - **Datos:** tabla o lista, tarjeta y chips de filtro.
   - **Respuesta al usuario:** diálogo de confirmación, aviso breve (*snackbar*), estado vacío e indicador de carga.
2. **Tokens de Material 3 en Tailwind.** Los colores por rol (`primary`, `on-primary`, `surface`, `error`…), la tipografía, las formas y la elevación se definen como variables de CSS en la configuración de Tailwind. Los componentes usan `bg-primary`, no colores sueltos, así que cambiar la marca es cambiar una paleta.
3. **Hoja de estilos fija.** Como todas las clases están en el catálogo, la hoja de estilos se genera una vez con el binario independiente de Tailwind y se incluye en el proyecto generado. No depende de una CDN ni de Node.
4. **El modelo usa componentes por su nombre.** Una plantilla de pantalla combina macros del catálogo (`{{ campo_texto("cantidad", etiqueta="Cantidad", tipo="number") }}`) y una lista corta de utilidades de distribución permitidas (columnas, separación). No escribe clases de color ni JavaScript.
5. **Una ficha por componente**, legible por máquina (JSON): para qué sirve, parámetros con su obligatoriedad y valores admitidos, reglas de UX y un ejemplo. Quien escribe una pantalla recibe solo las fichas de los componentes que necesita, para que quepa en ventanas pequeñas.
6. **Validación de la plantilla** (sin modelo, con el analizador de Jinja). Se rechaza con el motivo:
   - un componente que no está en el catálogo;
   - un parámetro obligatorio que falta o un valor no admitido;
   - una clase que no está permitida.
7. **Reglas de UX comprobadas sobre la página generada**, renderizada con datos de ejemplo:
   - un solo botón principal (relleno) por pantalla;
   - toda acción destructiva pasa por un diálogo de confirmación;
   - todo campo tiene etiqueta, y su error aparece junto a él;
   - después de cada acción hay un aviso de confirmación, con redirección después de enviar el formulario;
   - toda tabla o lista tiene estado vacío;
   - todas las pantallas se alcanzan desde la navegación.

   Las reglas que no se pueden comprobar automáticamente quedan como guía en las fichas.
8. **Interacción con HTMX** mediante parámetros de los componentes (`accion`, `destino`). El modelo no escribe JavaScript.
9. **Flujos de principio a fin como aceptación.** Los recorridos del contexto se convierten en tests protegidos, igual que los escenarios de la CLI ([ADR 0033](0033-escenarios-del-usuario-como-aceptacion.md)):
   - con el cliente de pruebas de FastAPI, buscando formularios y botones por su texto visible;
   - con Playwright solo donde haya interacción con HTMX.
10. **Arquetipo «web».** El motor genera la aplicación, las rutas del plan, la plantilla base con la navegación y los estáticos. El modelo implementa los manejadores (Python, que llaman al núcleo ya probado) y las plantillas de cada pantalla.

## Alternativas consideradas

- **Aplicación de una página en JavaScript (React o similar):** demasiado código con estado para un modelo de 3B, y difícil de comprobar.
- **Hoja de estilos mínima sin componentes:** se queda corta para aplicaciones de gestión, y el modelo tendría que componer el diseño él solo (dictado del usuario: «se limitaria bastante»).
- **Que el modelo escriba clases de Tailwind directamente:** inventa clases o las combina mal, y el diseño pierde coherencia entre pantallas.
- **Librería oficial `@material/web`:** está en mantenimiento y depende de componentes web en JavaScript. Un catálogo propio, basado en la especificación de Material 3, es más pequeño y lo controlamos.
- **Librerías de componentes de Tailwind de terceros (Flowbite, Material Tailwind):** no siguen Material 3 o están pensadas para React. Se pueden tomar como referencia visual.

## Consecuencias

- La web pasa a ser «una CLI con pantallas»: lo nuevo para el modelo son plantillas cortas hechas con piezas conocidas, y lo demás lo decide y comprueba el motor.
- La coherencia visual y las reglas básicas de UX quedan garantizadas por construcción.
- Coste: construir y mantener el catálogo (unos 15 componentes, sus fichas y sus tests) antes del peldaño 11.
- El catálogo es reutilizable por cualquier aplicación que genere la red, no solo la tienda.
