# Mediciones

Mediciones del sistema guardadas con su fecha, su método y sus datos, para poder compararlas y repetirlas. Los logs completos de cada ejecución quedan en `workspace/` (no versionado); aquí va lo que se midió y lo que se concluyó.

| Fecha | Medición | Conclusión |
|---|---|---|
| 2026-12-04 | [Ventana de contexto y memoria de la GPU por modelo](2026-12-04-ventanas-gpu.md) | `qwen3:4b` cabe entero en la GPU hasta 8192 tokens; `qwen2.5-coder:3b`, hasta 32 768. Los dos no caben a la vez. |
| 2026-12-04 | [Experimento E0–E3: implementar `main` del peldaño 8](2026-12-04-experimento-main.md) | Con la sección del contexto del usuario (E1), 7/7 en las 3 ejecuciones; sin ella, 5–6/7. |
| 2026-12-04 | [Peldaño 8 con los ADR 0035–0040](2026-12-04-peldano-8.md) | 100 %, 83,3 % y 76,9 %; el escenario se cumple en 2 de 3 (antes, en 0 de 3). |

Los resultados de la escalera de peldaños están en [H021](../historias/H021-empezar-por-una-funcion.md), [H024](../historias/H024-modelos-de-4b.md) y [H025](../historias/H025-peldanos-de-aplicacion.md).
| 2026-12-04 | [Peldaño 8 con órdenes decididas por el motor y ADR 0041](2026-12-04-peldano-8-arquitectura.md) | 100 %, 93,8 % y 100 %; escenario cumplido en 2 de 3; 2 repeticiones sin necesitar corrección. |
| 2026-12-04 | [Peldaño 8: 100 % en las 3 repeticiones](2026-12-04-peldano-8-final.md) | 100 %, 100 % y 100 %; escenario cumplido en 3 de 3. |
| 2026-12-04 | [Escalera completa 1–8 con todas las mejoras](2026-12-04-escalera-1-8.md) | 24 de 24 ejecuciones al 100 %; el peldaño 8 cumple el escenario en 3 de 3. |
| 2026-12-04 | [Modelos más pequeños: combinaciones D, C y B](2026-12-04-modelos-pequenos.md) | El planificador es lo primero que se rompe; el código de 1,5B basta para cálculos, no para ficheros ni CLI. |
| 2026-12-05 | [Sonda de Qwen3 8B como modelo único](2026-12-05-sonda-qwen3-8b.md) | 31–33 t/s, 86 % en la GPU, sin razonamiento previo. |
