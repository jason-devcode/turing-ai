# ADR 0040 — Cada función recibe la parte del contexto del usuario que la describe

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Relacionado con:** [H026](../historias/H026-diagnostico-peldano-8.md) (experimento E0–E3), [ADR 0038](0038-candidatos-y-exploracion.md), `enum_from`

## Contexto

El experimento controlado de [H026](../historias/H026-diagnostico-peldano-8.md) implementó `main` del peldaño 8 desde el stub, con el plan real de 3 ejecuciones, cambiando un solo factor:

| Variante | Pasos del escenario cumplidos (r1, r2, r3) |
|---|---|
| E0: lo que recibe hoy (stub, tests, catálogo) | 6, 5, 5 de 7 |
| **E1: E0 + la sección de la CLI del contexto del usuario** | **7, 7, 7 de 7**, al primer intento y sin corrección |
| E2: el escenario como tabla en lugar de código de test | 6, 6, 6 de 7 |

La causa principal no era la capacidad del modelo ni la iteración, sino **información perdida por el camino**. El contexto dice exactamente qué órdenes hay, qué mensajes se escriben y que `vender` no es una orden. El plan lo resume en una línea («Procesa la orden del usuario…») y quien implementa nunca lo ve. Los escenarios solo muestran casos sueltos, no la regla.

Además, el prompt de implementar ocupa unos 2400 tokens de una ventana de 4096: hay sitio para lo que hace falta.

## Decisión

1. **El planificador señala, para cada función, la sección del contexto que la describe** (`seccion`). La elige de la lista de títulos del contexto (`enum_from`), así que no puede inventarla.
2. **`validar_plan` extrae el texto de esa sección** (desde su título hasta el siguiente título del mismo nivel o superior, con sus subsecciones) y lo guarda en la función como `especificacion`.
3. **Lo reciben todas las células que trabajan sobre la función**: la que escribe sus tests, la que la implementa, la que la corrige y la que la reimplementa. Las instrucciones dicen que es lo que el usuario pide, en sus palabras, y que manda sobre las suposiciones del modelo (órdenes, mensajes, formatos).
4. **Cada célula sigue recibiendo solo lo que necesita**: una sección, no el contexto entero. Se aprovecha la ventana sin volver al contexto gigante.

## Consecuencias

- La especificación del usuario llega intacta a quien escribe el código, sin pasar por el resumen del plan.
- Es general: sirve para cualquier función y para cualquier contexto en Markdown con títulos.
- Si el contexto no tiene títulos, `especificacion` queda vacía y todo funciona como antes.
