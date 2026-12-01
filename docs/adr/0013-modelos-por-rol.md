# ADR 0013 — Modelos por rol

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H009](../historias/H009-combinar-modelos-por-tarea.md). Amplía el [ADR 0009](0009-contexto-minimo-y-retroalimentado.md) (punto 6, modelo por dominio).

## Contexto

Hasta ahora un dominio usaba un único modelo para todas sus células `llm`. Pero las tareas son distintas: entender requisitos en lenguaje natural y diseñar un plan no es lo mismo que escribir código. Entre los modelos pequeños, los generalistas entienden mejor el lenguaje y los de código escriben mejor código. Con un solo modelo hay que renunciar a una de las dos cosas.

## Decisión

1. `domain.json` declara **roles de modelo**:

   ```json
   "model": "qwen2.5-coder:3b",
   "models": { "lenguaje": "qwen2.5:3b", "codigo": "qwen2.5-coder:3b" }
   ```

   `model` es el modelo por defecto, para las células que no indican rol.
2. Una célula `llm` indica su rol con `"role": "codigo"`. Al cargar el dominio se valida que el rol exista en `models`.
3. **CLI:** `--model` cambia el modelo por defecto y `--role-model rol=modelo` (repetible) cambia el de un rol. Se crea un cliente por modelo distinto.
4. **Motor:** `Engine(domain, llm=..., llms={rol: cliente})`. Una célula con rol usa el cliente de su rol; si no tiene rol, usa el cliente por defecto. La caché ya distingue modelos, porque el nombre del modelo forma parte de la clave. El evento `llm` de la traza incluye el modelo que respondió.

## Alternativas consideradas

- **Nombre de modelo directamente en cada célula:** cambiar de modelo obligaría a editar muchas células; con roles se cambia en un solo sitio.
- **Elegir el modelo de forma automática según la tarea:** opaco y difícil de reproducir.

## Consecuencias

- Ollama carga y descarga modelos al alternar entre roles. Con dos modelos de 3B en una GPU de 6 GB caben los dos a la vez; con modelos más grandes habría penalización por recarga.
- El mismo dominio se puede probar con distintas combinaciones sin tocar sus células.
