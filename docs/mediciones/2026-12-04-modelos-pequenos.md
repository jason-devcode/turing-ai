# Modelos más pequeños con la red mejorada (H027): combinaciones D, C y B

- **Fecha:** 2026-12-04
- **Historia:** [H027](../historias/H027-modelos-mas-pequenos.md)
- **Código:** commit `56c0f73` (el mismo de la [escalera 1–8](2026-12-04-escalera-1-8.md))
- **Comando (por peldaño):** `scripts/medir_estrategias.py --context domains/dev_python/ejemplos/<peldaño>.md --comparar-revision --revision no --repeticiones 3 --set limites.funciones=<N> --role-model lenguaje=<modelo> --role-model codigo=<modelo> --out workspace/d<combinación><peldaño> --trace`
- **Scripts:** `workspace/scripts_caso/h027.sh` (D y C) y `workspace/scripts_caso/h027_b.sh` (B), no versionados
- **Referencia:** `qwen3:4b` + `qwen2.5-coder:3b`, 100 % en los peldaños 1–8 ([escalera 1–8](2026-12-04-escalera-1-8.md))

## Resultado

| Combinación | Lenguaje | Código | Peldaño 1 | Peldaño 4 | Peldaño 6 | Peldaño 8 |
|---|---|---|---|---|---|---|
| Referencia | `qwen3:4b` | `qwen2.5-coder:3b` | 100 % ×3 | 100 % ×3 | 100 % ×3 | 100 % ×3, escenario 3/3 |
| D | `qwen3:0.6b` | `qwen2.5-coder:0.5b` | 0 %, 0 % (r3 cortada) | — | — | — |
| C | `qwen3:1.7b` | `qwen2.5-coder:1.5b` | 100 % ×3 | r1 cortada | — | — |
| B | `qwen3:4b` | `qwen2.5-coder:1.5b` | 100 % ×3 | 100 % ×3 | 25 %, 75 %, 50 % | 44,4 %, 37,5 % (r3 cortada), escenario 0/2 |

«Cortada» quiere decir que el usuario paró la medición en esa repetición; «—», que no llegó a medirse.

## Detalle

### D: no pasa del plan
Con `qwen3:0.6b`, los 3 intentos de plan del peldaño 1 devuelven la firma con el cuerpo de la función dentro (`def calcular_precio_con_iva(...) -> float:\n    return precio_sin_iva * 1.21`), y el motor rechaza el plan. No llega a escribir código. Tiempos: 148 s y 79 s.

### C: el planificador de 1,7B inventa efectos
- **Peldaño 1:** 100 % en las 3 repeticiones (24, 13 y 13 s), con el mismo código en las tres.
- **Peldaño 4 (r1, cortada):** el plan declara «escribe … en un fichero» en tres cálculos puros (`precio_con_iva`, `total_de_una_linea`, `total_del_pedido`) y pierde los resultados de los ejemplos (`- 100` en lugar de `- 100 -> 121.0`). El motor decide el tipo de función por el efecto declarado, las trata como entrada y salida, y los tests salen sin sentido (`precio_con_iva(ruta)`).

### B: buen plan, modelo de código de 1,5B
- **Peldaños 1 y 4:** 100 % en las 3 repeticiones, en la mitad de tiempo que la referencia (32–37 s y 52–55 s). Escribe menos tests (3 en el peldaño 4, frente a 7) y valida de más en `total_pedido`.
- **Peldaño 6:** 25 %, 75 % y 50 %; en r3, `agregar_producto` sin tests.
- **Peldaño 8:** 44,4 % y 37,5 %, sin cumplir el escenario; en r1, `dar_alta` sin tests y una respuesta cortada por `max_tokens`.

## Conclusiones

1. **El primer rol que se rompe al bajar de tamaño es el planificador.** Con 0,6B no produce una firma válida; con 1,7B produce un plan válido en forma pero con efectos que el contexto no menciona.
2. **El modelo de código de 1,5B basta para cálculos**, pero no para la entrada y salida a ficheros ni para la CLI, donde hacen falta tests de ficheros, correcciones y escenarios.
3. **Punto débil del motor descubierto:** confía en el efecto que declara el planificador. Con `qwen3:4b` nunca había pasado. La solución estructural sería la misma que con las órdenes de la CLI: anclar el efecto de entrada y salida al contexto (solo si la sección de esa función habla de ficheros o de guardar). Queda pendiente.
4. Siguiente paso decidido por el usuario: subir de tamaño en lugar de bajar. Se elige `qwen3:8b` como modelo único ([ADR 0043](../adr/0043-qwen3-8b-modelo-unico.md), [sonda](2026-12-05-sonda-qwen3-8b.md)).
