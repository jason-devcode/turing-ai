# Peldaño 8 con órdenes decididas por el motor y ADR 0041

- **Fecha:** 2026-12-04
- **Comando:** `scripts/medir_estrategias.py --context domains/dev_python/ejemplos/n8_cli_inventario.md --comparar-revision --revision no --repeticiones 3 --set limites.funciones=8 --out workspace/m8f`
- **Modelos:** `qwen3:4b` (lenguaje, ventana 8192, respuesta 4096) + `qwen2.5-coder:3b` (código, ventana 32 768, respuesta 4096)
- **Código:** commits hasta `ac7f042` (órdenes decididas por el motor, ADR 0041, respuestas de 4096 tokens)

## Resultado

| Repetición | Tests | Funciones con tests | Escenario del usuario | Éxito | Vueltas de corrección | Tiempo (carga de modelos) |
|---|---|---|---|---|---|---|
| r1 (semilla 43) | 16/16 | 9/9 | ✅ 1/1 | **100 %** | 1 (todo en verde a la primera) | 390 s (22 s) |
| r2 (semilla 44) | 15/16 | 9/9 | ❌ 0/1 | 93,8 % | 5 | 546 s (19 s) |
| r3 (semilla 45) | 16/16 | 9/9 | ✅ 1/1 | **100 %** | 1 (todo en verde a la primera) | 458 s (19 s) |

Evolución del peldaño 8 (éxito por repetición; escenario cumplido):

| Medición | r1 | r2 | r3 | Escenario |
|---|---|---|---|---|
| Antes de H026 (`m8c`) | 78,9 % | 89,5 % | 89,5 % | 0 de 3 |
| ADR 0035–0040 (`m8e`) | 100 % | 83,3 % | 76,9 % | 2 de 3 |
| **Órdenes del motor + ADR 0041 (`m8f`)** | **100 %** | **93,8 %** | **100 %** | **2 de 3** |

En las 3 repeticiones el motor creó `orden_alta`, `orden_valor`, `orden_agotados` y el despachador `main`; el plan salió válido al primer intento; ninguna respuesta se cortó por `max_tokens`.

## Qué falla en r2

- `orden_valor` abre `tienda.json` directamente en lugar de usar `cargar_inventario` (que devuelve `[]` si no existe), así que el primer `valor` escribe `Error: [Errno 2] No such file or directory: 'tienda.json'`.
- En 3 de 5 vueltas, las 2 candidatas de corrección eran inválidas: el modelo devolvió solo las ediciones, sin las líneas `objetivo:` y `explicacion:`, que el esquema exigía.
- En otra vuelta, el texto de `BUSCAR` era el mensaje de la salida del programa, no una línea del código.
- Las correcciones rechazadas no contaban para pasar a reimplementar desde el stub, así que el ciclo no escaló.

## Revisión del código de r1 (100 %)

Cumple el escenario, pero tiene un error que el escenario no recorre: `agotados` con el inventario vacío escribe `Error: no se pudo cargar el inventario` en lugar de `Agotados: ninguno`. También duplica lógica (`orden_alta` no usa `dar_alta`) y añade validaciones que no se piden. → Pendiente: comprobar también las salidas explícitas de la especificación que el escenario no ejercita.
