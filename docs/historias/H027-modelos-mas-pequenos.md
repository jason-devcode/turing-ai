# H027 — Probar modelos más pequeños con la red mejorada

- **Estado:** Hecha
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

## Dictado posterior: subir de tamaño

> entonces combinemos el de codigo del C con un planificador que sabemos que hace bien los planes

> estaba pensando usar esto del offloading para cargar modelos para planing y code mas grandes

> Me interesa uno que sea bueno para planificar y para codigo y que sea rapido

> Funciona bastante bien la verdad, lo usaremos para este sistema

> Y documenta este modelo y como lo configuramos para que fuera rapido

**Interpretación:** tras ver que los modelos pequeños fallan primero en el plan, se buscó un modelo más grande que siga siendo rápido en la GPU de 6 GB. Se descartaron el reparto entre GPU y CPU de modelos grandes (MoE de 30B: no caben; `qwen2.5-coder:14b` en 3 bits: el 37 % en la CPU) y se eligió **Qwen3 8B en IQ4_XS como modelo único**, con la caché de la ventana en 8 bits y una ventana de 8192 tokens ([ADR 0043](../adr/0043-qwen3-8b-modelo-unico.md), [guía](../modelo-local.md)).

## Resultados

- [Combinaciones D, C y B](../mediciones/2026-12-04-modelos-pequenos.md): con 0,6B el plan no es válido; con 1,7B el planificador inventa efectos; con `qwen3:4b` + `qwen2.5-coder:1.5b`, 100 % en los cálculos, pero 25–75 % en ficheros y 37–44 % en la CLI.
- [Sonda de Qwen3 8B](../mediciones/2026-12-05-sonda-qwen3-8b.md): 31–33 tokens por segundo, el 86 % en la GPU y sin razonamiento previo.

## Historias de usuario

- [x] Modelos descargados: `qwen3:1.7b`, `qwen3:0.6b`, `qwen2.5-coder:1.5b`, `qwen2.5-coder:0.5b`.
- [x] Combinaciones D, C y B medidas (D y C incompletas, paradas por el usuario; A sin medir, se cambió de rumbo).
- [x] Comparación con la referencia guardada en `docs/mediciones/`.
- [x] Modelo elegido y su configuración documentados ([ADR 0043](../adr/0043-qwen3-8b-modelo-unico.md), [guía](../modelo-local.md)).
- [ ] Escalera 1–8 medida con Qwen3 8B como modelo único.

## Trazabilidad

- [H024](H024-modelos-de-4b.md), [H025](H025-peldanos-de-aplicacion.md) (H025.4), [H026](H026-diagnostico-peldano-8.md).
