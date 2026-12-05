# Peldaño 8 (CLI del inventario): 100 % en las 3 repeticiones

- **Fecha:** 2026-12-04
- **Comando:** `scripts/medir_estrategias.py --context domains/dev_python/ejemplos/n8_cli_inventario.md --comparar-revision --revision no --repeticiones 3 --set limites.funciones=8 --out workspace/m8g`
- **Modelos:** `qwen3:4b` (lenguaje, ventana 8192, respuesta 4096) + `qwen2.5-coder:3b` (código, ventana 32 768, respuesta 4096)
- **Código:** commit `56c0f73`

## Resultado

| Repetición | Tests | Funciones con tests | Escenario del usuario | Éxito | Intentos de plan | Tiempo (carga de modelos) | Prompt más largo |
|---|---|---|---|---|---|---|---|
| r1 (semilla 43) | 16/16 | 9/9 | ✅ 1/1 | **100 %** | 1 | 346 s (25 s) | 3026 tokens |
| r2 (semilla 44) | 16/16 | 9/9 | ✅ 1/1 | **100 %** | 1 | 465 s (18 s) | 3026 tokens |
| r3 (semilla 45) | 16/16 | 9/9 | ✅ 1/1 | **100 %** | 1 | 480 s (22 s) | 3026 tokens |

Ninguna respuesta cortada por `max_tokens` ni llamada que no cupiera en la ventana.

## Evolución del peldaño 8

| Medición | r1 | r2 | r3 | Escenario cumplido |
|---|---|---|---|---|
| Antes de H026 (`m8c`) | 78,9 % | 89,5 % | 89,5 % | 0 de 3 |
| ADR 0035–0040 (`m8e`) | 100 % | 83,3 % | 76,9 % | 2 de 3 |
| Órdenes del motor + ADR 0041 (`m8f`) | 100 % | 93,8 % | 100 % | 2 de 3 |
| **+ metadatos opcionales, escalado y borde no duplicado (`m8g`)** | **100 %** | **100 %** | **100 %** | **3 de 3** |

## Qué lo hizo posible (en orden de impacto, según H026)

1. **La especificación del usuario llega a quien implementa** ([ADR 0040](../adr/0040-seccion-del-contexto-por-funcion.md)): experimento E1, de 5–6/7 a 7/7.
2. **El motor decide la forma de la CLI** ([ADR 0036](../adr/0036-cli-con-despachador-y-una-funcion-por-orden.md)): las órdenes y el despachador ya no dependen de que el modelo los proponga.
3. **El motor decide por el contenido, no por las etiquetas** ([ADR 0041](../adr/0041-el-motor-decide-por-el-contenido.md)): 34 de 35 bloques que antes se rechazaban se aprovechan; nombres con tildes; metadatos opcionales.
4. **Ciclo de corrección que converge** ([ADR 0035](../adr/0035-correcciones-como-ediciones.md), [ADR 0037](../adr/0037-politica-de-iteracion.md), [ADR 0038](../adr/0038-candidatos-y-exploracion.md)): ediciones, prioridad a lo protegido, candidatos elegidos por los tests y escalado a reimplementar también tras rechazos.
5. **Reglas de diseño comprobadas por el motor** ([ADR 0030](../adr/0030-nucleo-puro-y-bordes-de-entrada-salida.md)): ninguna función duplica un borde de entrada y salida.
