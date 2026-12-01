# H024 — Probar modelos de 4B

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Relacionada con:** [H008](H008-comparar-modelos.md), [H009](H009-combinar-modelos-por-tarea.md), [H023](H023-validadores-estandar.md)

## Dictado

> que otros modelos hay que sean pequeños

> Bien probemos con los de 4B

## Interpretación

Tras revisar los modelos pequeños disponibles en Ollama, se prueban los de unos 4B que caben, junto a un modelo de 3B, en la GPU del usuario (RTX 3060, 6 GB):

- **`qwen3:4b`**: la generación siguiente a `qwen2.5`, con mejor razonamiento.
- **`gemma3:4b`**: de Google, pequeño y rápido.

**Hipótesis:** los fallos que quedan son sobre todo de razonamiento del modelo general (plan, descripciones y tests que no respetan los ejemplos), así que cambiar el modelo del rol `lenguaje` debería notarse más que cambiar el de `codigo`.

**Diseño de la medición** (`medir_estrategias.py`, red completa, 3 repeticiones):

| Combinación | Rol `lenguaje` | Rol `codigo` |
|---|---|---|
| Referencia (H023) | `qwen2.5:3b` | `qwen2.5-coder:3b` |
| A | `qwen3:4b` | `qwen2.5-coder:3b` |
| B | `gemma3:4b` | `qwen2.5-coder:3b` |
| C | `qwen3:4b` | `qwen3:4b` |

Primero en el **peldaño 4**, el único que no está al 100 %. La combinación que mejore se comprobará después en los peldaños 1–3, para descartar retrocesos.

**Suposición:** `qwen3` tiene un modo de razonamiento previo («thinking»). Si con la salida en JSON lo activa y alarga las respuestas, se desactivará en el cliente de Ollama.

## Historias de usuario

### H024.1 — Modelos de 4B disponibles

- [x] `qwen3:4b` y `gemma3:4b` descargados y respondiendo en JSON con el esquema de la red.
- [x] `qwen3:4b` necesitaba desactivar el razonamiento previo: con `think` activo gastó los 1024 tokens pensando y devolvió el contenido vacío (39 s); con `think: false` respondió en 0,8 s con JSON correcto. El cliente de Ollama envía ahora `think: false` por defecto; los modelos sin ese modo lo aceptan sin error.

### H024.2 — Comparación medida

- [x] Peldaño 4 con las combinaciones A, B y C (3 repeticiones), frente a la referencia.
- [x] Si alguna mejora, peldaños 1–3 con ella.

#### Resultado (2026-12-01)

| Combinación | Peldaño 4 | Observación |
|---|---|---|
| Referencia: `qwen2.5:3b` + `qwen2.5-coder:3b` | 77,8 % (91 s) | Los tests de H023 cambian los argumentos y mantienen el resultado. |
| **A: `qwen3:4b` + `qwen2.5-coder:3b`** | **100 % en las 3 repeticiones (46 s)** | Plan válido al primer intento y tests coherentes con los ejemplos. |
| B: `gemma3:4b` + `qwen2.5-coder:3b` | Parada en la repetición 1 | En la vuelta 4 de corrección seguía en 8/9 tests; una corrección cambió el nombre de la función. |
| C: `qwen3:4b` para todo | Parada en la repetición 3 (0/0 en las dos primeras) | Como modelo de código se inventa nombres (`calculador_precio_con_iva`) y escribe código que no compila: no inserta ningún test. |

Peldaños 1–3 con la combinación A: **100 %** en las 3 repeticiones de cada uno (33 s, 34 s y 26 s de media).

- **Se confirma la hipótesis:** el fallo de «dos fuentes de verdad» del peldaño 4 venía del razonamiento del modelo general. Con un planificador mejor, las descripciones y los ejemplos del plan son coherentes y los tests ya no se contradicen con ellos. No ha hecho falta ningún parche.
- **La combinación A pasa a ser la de por defecto** en `domains/dev_python/domain.json`.
- La lista de modelos por debajo de 7B que quedan por probar está en [docs/modelos-candidatos.md](../modelos-candidatos.md) ([H025](H025-peldanos-de-aplicacion.md)).

## Trazabilidad

- [ADR 0013](../adr/0013-modelos-por-rol.md) (modelos por rol), [ADR 0024](../adr/0024-medicion-con-plan-fijo.md) (medición).
