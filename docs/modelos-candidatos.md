# Modelos candidatos (por debajo de 7B)

Lista de modelos de Ollama para probar en los roles de la red cuando haya suficientes peldaños con forma de aplicación ([H025](historias/H025-peldanos-de-aplicacion.md)). Etiquetas comprobadas en `ollama.com/library` el 2026-12-01.

## Ya probados (no se repiten)

| Modelo | Rol | Resultado | Historia |
|---|---|---|---|
| `qwen3:4b` | `lenguaje` | **El mejor:** peldaño 4 al 100 % en 46 s. Es el planificador por defecto. | [H024](historias/H024-modelos-de-4b.md) |
| `qwen2.5-coder:3b` | `codigo` | **El mejor:** modelo de código por defecto. | [H009](historias/H009-combinar-modelos-por-tarea.md) |
| `qwen2.5:3b` | `lenguaje` | Peor: peldaño 4 al 77,8 % en 91 s. | [H023](historias/H023-validadores-estandar.md) |
| `gemma3:4b` | `lenguaje` | Peor: se atasca en el ciclo de corrección y cambia el nombre de las funciones. | H024 |
| `qwen3:4b` | `codigo` | Peor: se inventa nombres de función y escribe código que no compila (0 tests insertados). | H024 |
| `qwen2.5-coder:7b` | `codigo` | Descartado por lento (7B). | [H008](historias/H008-comparar-modelos.md) |

## Por probar en el rol `lenguaje` (planificar, revisar, describir)

| Modelo | Tamaño | Notas |
|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 4B | Revisión de `qwen3:4b` sin razonamiento previo, ajustada para seguir instrucciones. |
| `qwen3:4b-thinking-2507-q4_K_M` | 4B | Revisión con razonamiento. Hay que darle más `max_tokens` o mantener `think: false`. |
| `qwen3:1.7b` | 1,7B | Si aguanta, el ciclo sería mucho más rápido. |
| `qwen3:0.6b` | 0,6B | Límite inferior de la familia, como referencia. |
| `phi4-mini:3.8b` | 3,8B | Microsoft; bueno en razonamiento y matemáticas para su tamaño. |
| `phi4-mini-reasoning` | 3,8B | Variante de razonamiento. |
| `phi3.5:3.8b` | 3,8B | Generación anterior de Phi. |
| `granite4:3b` | 3B | IBM; pensado para salida estructurada y herramientas. |
| `granite4:1b` | 1B | Versión mínima de Granite 4. |
| `granite3.3:2b` | 2B | Generación anterior de Granite. |
| `granite3.1-moe:3b` | 3B (MoE) | Mezcla de expertos; rápido. |
| `ministral-3:3b` | 3B | Mistral. |
| `llama3.2:3b` | 3B | Meta; referencia habitual. |
| `llama3.2:1b` | 1B | |
| `gemma3n:e4b` | ~4B efectivos | Variante eficiente de Gemma (gemma3:4b salió mal; expectativa baja). |
| `gemma3n:e2b` | ~2B efectivos | |
| `exaone3.5:2.4b` | 2,4B | LG; bueno en instrucciones. |
| `exaone-deep:2.4b` | 2,4B | Variante de razonamiento. |
| `falcon3:3b` | 3B | TII. |
| `hermes3:3b` | 3B | Ajustado para JSON y llamadas a funciones. |
| `cogito:3b` | 3B | Razonamiento híbrido. |
| `nemotron-mini:4b` | 4B | NVIDIA; pensado para rol y llamadas a funciones. |
| `smollm2:1.7b` | 1,7B | Hugging Face. |
| `deepseek-r1:1.5b` | 1,5B | Razonamiento; probablemente flojo en JSON. |
| `qwen2.5:1.5b` | 1,5B | |

## Por probar en el rol `codigo` (implementar, tests, corregir)

| Modelo | Tamaño | Notas |
|---|---|---|
| `qwen2.5-coder:1.5b` | 1,5B | ¿Se puede bajar de tamaño sin perder? |
| `qwen2.5-coder:0.5b` | 0,5B | Límite inferior. |
| `deepcoder:1.5b` | 1,5B | Razonamiento sobre código. |
| `opencoder:1.5b` | 1,5B | |
| `yi-coder:1.5b` | 1,5B | |
| `stable-code:3b` | 3B | Stability AI. |
| `starcoder2:3b` | 3B | Modelo de completado; puede no seguir bien las instrucciones. |
| `codegemma:2b` | 2B | Modelo de completado. |
| `granite-code:3b` | 3B | IBM. |
| `deepseek-coder:1.3b` | 1,3B | Generación antigua. |
| `phi4-mini:3.8b` | 3,8B | Generalista con buen código; también candidato aquí. |
| `granite4:3b` | 3B | Generalista; también candidato aquí. |
| `qwen3:4b-instruct-2507-q4_K_M` | 4B | `qwen3:4b` falló como modelo de código; la revisión instruct puede ser distinta. |

## Cómo se probarán

Probar todas las parejas es inviable: unas 25 × 13 combinaciones, por 3 repeticiones y varios peldaños. Por eso se hará por fases:

1. **Criba de JSON:** una llamada con el esquema de la red a cada modelo; se descartan los que no devuelven JSON válido.
2. **Rol `lenguaje`:** cada candidato con `codigo=qwen2.5-coder:3b`, en todos los peldaños, con 3 repeticiones.
3. **Rol `codigo`:** cada candidato con el mejor modelo de `lenguaje` de la fase 2.
4. **Cruce final:** las 3 mejores de cada rol entre sí (9 combinaciones).

Métricas: % de tests en verde, tiempo, intentos de plan y vueltas de corrección.
