# ADR 0043 — Qwen3 8B (IQ4_XS) como modelo único para los dos roles

- **Estado:** Aceptado
- **Fecha:** 2026-12-05
- **Relacionado con:** [H027](../historias/H027-modelos-mas-pequenos.md), [ADR 0013](0013-modelos-por-rol.md) (modelos por rol), [ADR 0039](0039-funciones-pequenas-y-modelos-cargados.md) (modelos cargados en memoria), [guía del modelo local](../modelo-local.md)

## Contexto

- Con `qwen3:4b` (lenguaje) y `qwen2.5-coder:3b` (código), la escalera 1–8 sale al 100 % ([medición](../mediciones/2026-12-04-escalera-1-8.md)). Al bajar de tamaño (H027), el primer rol que se rompe es el planificador, y el modelo de código de 1,5B no basta para ficheros ni para la CLI ([medición](../mediciones/2026-12-04-modelos-pequenos.md)). Para los peldaños 9–11 (aplicación más grande, API y web) conviene más capacidad, no menos.
- El equipo tiene una GPU de 6 GB. Un modelo que no cabe en la VRAM pasa capas a la RAM y se vuelve lento: `qwen2.5-coder:14b` en IQ3_XS dejaba el 37 % en la CPU incluso con una ventana de 4096.
- Con dos modelos por rol, Ollama los alterna en la GPU, porque no caben juntos, y cada cambio cuesta 10–25 s.
- El usuario probó Qwen3 8B en el chat de Ollama y decidió: «Funciona bastante bien la verdad, lo usaremos para este sistema».

## Decisión

1. **Modelo único para `lenguaje` y `codigo`:** `hf.co/unsloth/Qwen3-8B-GGUF:IQ4_XS`, también como modelo por defecto del dominio `dev_python`.
2. **Ventana de 8192 tokens en los dos roles** (`contexto` en `domain.json`). El prompt más largo medido es de unos 3500 tokens y la respuesta está limitada a 4096.
3. **Requisito del servidor de Ollama:** caché de la ventana en 8 bits (`OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`), configurada en el servicio de systemd. Los pasos están en la [guía](../modelo-local.md).
4. Se mantienen `think: false`, `keep_alive` de 30 minutos y `max_tokens` de 4096 en los dos roles.
5. Los roles se conservan en `domain.json` ([ADR 0013](0013-modelos-por-rol.md)): si más adelante conviene otro modelo para un rol, se cambia solo ese.

## Alternativas consideradas

- **Mantener `qwen3:4b` + `qwen2.5-coder:3b`:** funciona en la escalera 1–8, pero tiene menos margen para aplicaciones más grandes y paga el cambio de modelo en cada ejecución.
- **`qwen2.5-coder:14b` en 3 bits:** el 37 % queda en la CPU, va lento, y como planificador no aporta.
- **Modelos MoE de 30B (`qwen3:30b-a3b`):** ~18 GB en Q4; no caben en 6 GB de VRAM + 15 GB de RAM.
- **Qwen3 8B en Q4_K_M (librería de Ollama, 5,2 GB):** 0,6 GB más que IQ4_XS, con más capas en la CPU.
- **Seed-Coder 8B:** muy bueno en código, pero no está pensado para planificar.

## Consecuencias

- La medición de referencia cambia: hay que volver a medir la escalera 1–8 con el modelo único.
- El rendimiento depende de la configuración del servidor de Ollama, que no está en el repositorio: la guía lo documenta y la sonda permite comprobarlo.
- La velocidad depende de la VRAM libre: con aplicaciones que usan la GPU abiertas, parte del modelo pasa a la CPU.
- La red sigue sin depender del modelo: cambiar de modelo es cambiar `domain.json`.
