# ADR 0015 — Acotar las salidas de los modelos pequeños y priorizar las correcciones por impacto

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H010](../historias/H010-acotar-salidas-y-priorizar-correcciones.md). Amplía los ADRs [0012](0012-retroalimentacion-del-ciclo-de-correccion.md) (rotación de fallos) y [0013](0013-modelos-por-rol.md) (modelos por rol).

## Contexto

Ejecución con `qwen2.5:3b` + `qwen2.5-coder:3b`: 18 minutos, 59 tests y 30 en verde. En la traza:

- El modelo de código escribió hasta 36 tests en un módulo. 22 respuestas se cortaron por `num_predict` (2048 tokens) y se reintentaron; esas respuestas largas fueron la mayor parte del tiempo.
- El ciclo de corrección rotaba **por test**: 8 vueltas arreglaron unos pocos tests, mientras que 8 fallos compartían una misma causa en una sola función.

## Decisión

1. **Salidas acotadas.** Las tareas del LLM se diseñan para respuestas cortas: como máximo 3 métodos de test por función. La herramienta que recibe la respuesta impone el límite (se queda con los 3 primeros y lo registra), porque el modelo no siempre lo respeta.
2. **Longitud máxima por rol.** `domain.json` admite `"max_tokens": {"rol": n}`, que se pasa como `num_predict` al cliente de ese rol. En `dev_python`, `codigo` usa 1024: una función o tres tests caben de sobra, y una respuesta desbocada se corta en la mitad de tiempo.
3. **Corrección por grupos.** `elegir_fallo` agrupa los fallos por la **función probada**: la de la traza si la implementación lanzó el error y, si no, la del plan que llama el código del test. Elige el grupo menos intentado y, a igualdad, el más numeroso. Al fallo elegido le añade `grupo`, `grupo_tamano` y hasta 3 `otros_fallos` del grupo (test y última línea del mensaje), que llegan al LLM. El historial de intentos se lleva por grupo, no por test.

## Alternativas consideradas

- **Pasar todos los fallos de la función al LLM:** demasiado contexto para un 3B; 3 fallos de ejemplo bastan para ver que la causa es común.
- **Corregir la función entera reescribiéndola desde cero:** pierde lo que ya funciona y no garantiza converger.
- **Un único `num_predict` más bajo para todos:** el plan del modelo general necesita más longitud que una función.

## Consecuencias

- Menos tests por función significa menos cobertura, aunque es abarcable para un modelo pequeño. Si hace falta más cobertura, se puede ampliar en una fase posterior con la implementación ya en verde.
- Un fallo cuya función no se puede deducir forma su propio grupo (por test), como antes.
