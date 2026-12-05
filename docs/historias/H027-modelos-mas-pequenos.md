# H027 — Probar modelos más pequeños con la red mejorada

- **Estado:** En curso
- **Fecha:** 2026-12-04
- **Nace de:** [H026](H026-diagnostico-peldano-8.md) (escalera 1–8 con todas las mejoras) y [docs/modelos-candidatos.md](../modelos-candidatos.md)

## Dictado

> una vez se complete esta vuelta vamos a hacer una prueba con modelos más pequeños a ver que tal es su desempeño, no importa que fallen sólo es para medir que tal les va

## Interpretación

Con la red mejorada (ADR 0030–0041), medir hasta dónde llegan modelos más pequeños que la combinación actual (`qwen3:4b` + `qwen2.5-coder:3b`). No se busca que pasen, sino saber cuánto aporta el tamaño de cada rol ahora que la red les da más ayuda (especificación por función, interfaz decidida por el motor, decisiones por el contenido…).

**Diseño:** cambiar un solo rol cada vez, para separar su efecto:

| Combinación | Rol `lenguaje` | Rol `codigo` | Qué mide |
|---|---|---|---|
| Referencia | `qwen3:4b` | `qwen2.5-coder:3b` | la escalera 1–8 de H026 |
| A | `qwen3:1.7b` | `qwen2.5-coder:3b` | un planificador más pequeño |
| B | `qwen3:4b` | `qwen2.5-coder:1.5b` | un modelo de código más pequeño |
| C | `qwen3:1.7b` | `qwen2.5-coder:1.5b` | los dos más pequeños |
| D | `qwen3:0.6b` | `qwen2.5-coder:0.5b` | el mínimo de cada familia |

- **Orden:** primero la combinación D y después la C (decisión del usuario: «pirmero el D», «Primer D y luego C»); A y B quedan para después.
- **Cambio sobre la marcha (2026-12-04):**
  - La D no pasa del plan: con `qwen3:0.6b` los 3 intentos de plan del peldaño 1 devuelven la firma con el cuerpo de la función y se rechazan (0 % en 2 repeticiones; la tercera quedó cortada). El usuario la paró y lanzó solo la C.
  - La C pasa el peldaño 1 (3/3 al 100 %), pero en el peldaño 4 `qwen3:1.7b` declara «escribe … en un fichero» en tres cálculos puros y pierde los resultados de los ejemplos. El motor los trata como entrada y salida y los tests salen sin sentido (`precio_con_iva(ruta)`).
  - Decisión del usuario: «entonces combinemos el de codigo del C con un planificador que sabemos que hace bien los planes». Se para la C y se mide la **B** (`qwen3:4b` + `qwen2.5-coder:1.5b`), para medir el modelo de código pequeño con un plan bueno.
- **Peldaños:** 1 (una función), 4 (dos módulos), 6 (entrada y salida a ficheros) y 8 (CLI completa), uno por tipo de dificultad; 3 repeticiones cada uno.
- **Se registra** el éxito, los escenarios, las funciones con tests, el tiempo, los tokens, las respuestas cortadas y los intentos de plan. Resultado en `docs/mediciones/`, también si fallan.

## Historias de usuario

- [ ] Modelos descargados: `qwen3:1.7b`, `qwen3:0.6b`, `qwen2.5-coder:1.5b`, `qwen2.5-coder:0.5b`.
- [ ] Combinaciones A–D medidas en los peldaños 1, 4, 6 y 8.
- [ ] Comparación con la referencia guardada en `docs/mediciones/`.

## Trazabilidad

- [H024](H024-modelos-de-4b.md), [H025](H025-peldanos-de-aplicacion.md) (H025.4), [H026](H026-diagnostico-peldano-8.md).
