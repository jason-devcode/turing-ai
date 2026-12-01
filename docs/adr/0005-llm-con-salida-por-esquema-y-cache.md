# ADR 0005 — LLM con salida por esquema, validación y caché

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0001](../prd/0001-red-de-celulas-deterministas.md), [ADR 0002](0002-el-llm-propone-el-motor-decide.md)

## Contexto

Incluso con `temperature=0` y `seed` fija, Ollama no devuelve siempre lo mismo (lo comprobamos con `qwen2.5:7b`). Además, los modelos pequeños se salen del formato pedido si la salida es texto libre.

## Decisión

Una célula con sección `llm` declara:

- `instructions`: qué debe interpretar.
- `inputs`: claves de facts que se le pasan (solo esas; el LLM no ve toda la pizarra).
- `output`: propiedades de un esquema JSON (`type`, `enum`, `minimum`, `maximum`). Todas son obligatorias.

El motor:

1. Construye el esquema completo y lo envía en el campo `format` de Ollama (salida estructurada), con `temperature=0` y `seed` fija.
2. **Valida** la respuesta contra el esquema; si no es válida, reintenta hasta `max_retries` incluyendo los errores en el siguiente intento. Si se agotan los reintentos, la célula escribe `<célula>.llm_error` y los facts de salida quedan como `null`.
3. Guarda cada salida como fact `<célula>.<propiedad>`.
4. **Cachea** la respuesta válida en disco, con clave `sha256(modelo, instrucciones, esquema, entradas)`. Con los mismos datos, una re-ejecución devuelve exactamente la misma respuesta sin llamar al modelo. La caché se puede desactivar o borrar para forzar una nueva respuesta.

## Alternativas consideradas

- **Confiar en `temperature=0`:** comprobado que no basta.
- **Votación (N llamadas y mayoría):** reduce la variabilidad pero multiplica el coste; se pospone. Con la caché, la reproducibilidad ya está cubierta.
- **Validación con la librería `jsonschema`:** añade una dependencia; para `type`/`enum`/rangos basta un validador mínimo propio.

## Consecuencias

- Las ejecuciones con LLM son reproducibles mientras exista la caché, y por tanto testeables.
- El LLM recibe un contexto mínimo (solo `inputs`), lo que mejora la precisión de modelos pequeños.
- La caché debe invalidarse a mano si cambia el modelo de forma que no se refleje en su nombre.
