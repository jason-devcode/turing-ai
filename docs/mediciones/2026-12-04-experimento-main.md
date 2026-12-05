# Experimento controlado: implementar `main` del peldaño 8 (E0–E3)

- **Fecha:** 2026-12-04
- **Script:** `workspace/scripts_caso/experimento_main.py`
- **Datos:** el plan real de las 3 ejecuciones de la medición `m8c` del peldaño 8 (semillas 43, 44 y 45), modelo de código `qwen2.5-coder:3b`
- **Relacionado con:** [H026](../historias/H026-diagnostico-peldano-8.md), [ADR 0040](../adr/0040-seccion-del-contexto-por-funcion.md)

## Método

Se implementa `main` desde el stub, una vez por ejecución, cambiando un solo factor cada vez, y se cuenta cuántos de los 7 pasos del escenario del usuario cumple la `main` recién implementada, **sin ciclo de corrección**.

| Variante | Qué recibe quien implementa |
|---|---|
| E0 | Lo de entonces: stub, tests (con el escenario dentro del código de test) y catálogo |
| E1 | E0 + la sección de la CLI del contexto del usuario, en lenguaje de negocio |
| E2 | E0 con el escenario como tabla «orden → salida esperada → código» en lugar de código de test |
| E3 | E2 con otro modelo de código (`qwen3:4b`) |

## Resultado

| Variante | r1 | r2 | r3 |
|---|---|---|---|
| E0 | 6/7 | 5/7 | 5/7 |
| **E1** | **7/7** | **7/7** | **7/7** |
| E2 | 6/7 | 6/7 | 6/7 |
| E3 | sin datos: la ejecución se interrumpió tras E2 | | |

Pasos que fallan:

- E0: el alta repetida escribe su propio mensaje (`Error: el código 'A1' ya está en el inventario`) en lugar de `Error: no se pudo dar de alta A1` (r2, r3), y `vender A1 1` se trata como una orden que existe (`Vendido 1 unidades de A1`) en lugar de `Orden no válida` (r1, r2, r3).
- E2: solo `vender A1 1` (r1, r2, r3).
- E1: ninguno. Las tres implementaciones cumplen el escenario completo al primer intento.

## Conclusión

La causa principal del fallo del peldaño 8 no era la capacidad del modelo de 3B ni el ciclo de corrección, sino **información perdida**: la especificación de la CLI (órdenes, mensajes y qué no es una orden) estaba en el contexto, pero el plan la resumía en una línea y quien implementa no la veía. Presentar el escenario como tabla ayuda algo (E2), pero no sustituye a la regla escrita por el usuario. → [ADR 0040](../adr/0040-seccion-del-contexto-por-funcion.md).

E3 queda **no concluyente**. No se repite tal cual porque el código ha cambiado desde entonces (por ejemplo, el límite de 40 líneas del [ADR 0039](../adr/0039-funciones-pequenas-y-modelos-cargados.md)) y ya no sería comparable.
