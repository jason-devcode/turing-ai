# ADR 0006 — Iteración: `loop` y `foreach` con ámbitos de disparo y detección de atasco

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0002](../prd/0002-constructor-de-sistemas-con-llms-pequenos.md), [H004](../historias/H004-red-que-escribe-codigo-python.md). Amplía el [ADR 0004](0004-celulas-declarativas-y-dominios.md), que limitaba cada célula a un disparo por ejecución.

## Contexto

Escribir código exige ciclos (escribir → probar → corregir) y recorrer listas (un paso por fichero o función del plan). Con la regla "cada célula se dispara una vez", una red no puede iterar. Permitir ciclos libres en las aristas haría la ejecución impredecible y podría no terminar.

## Decisión

Se añaden dos secciones a la célula, que son la **única** forma de iterar:

```json
"foreach": { "in": "plan.funciones", "as": "fn", "body": "test_funcion", "max_items": 50 }
```

```json
"loop": { "body": "corregir", "until": "pruebas.ok", "max_iter": 5, "progress": "pruebas.firma", "patience": 2 }
```

- **`foreach`:** evalúa `in` (debe dar una lista) y, por cada elemento, escribe el fact `<as>` (y sus campos aplanados, ver ADR 0009), escribe `<as>.index` y dispara la célula `body`.
- **`loop`:** escribe `<célula>.iter` y dispara `body`. Después de cada vuelta evalúa `until`; si se cumple, termina. Si no, vuelve a empezar hasta `max_iter`.
- **Ámbitos de disparo:** cada vuelta de `loop` y cada elemento de `foreach` abre un **ámbito nuevo**. Dentro de un ámbito, una célula se dispara como máximo una vez, así que la sub-red se puede volver a ejecutar en la siguiente vuelta, pero sigue sin poder entrar en un ciclo dentro de la misma vuelta. Las aristas siguen sin crear ciclos.
- **Detección de atasco:** si se define `progress`, el motor guarda su valor al final de cada vuelta. Si el valor no cambia durante `patience` vueltas seguidas (por defecto 1), el bucle se detiene. Por ejemplo, si la firma de los tests que fallan es la misma, el bucle no avanza.
- **Facts de resultado del bucle:** `<célula>.loop.iteraciones`, `<célula>.loop.terminado` (se cumplió `until`), `<célula>.loop.atasco` (se detuvo por atasco) y `<célula>.loop.agotado` (se alcanzó `max_iter`).
- **Orden dentro de la célula:** `sense` → `llm` → `checks` → `writes` → `act` → `foreach` → `loop` → `conclusion` → `edges` → `summary`. La conclusión puede así describir el resultado de la iteración.
- Los límites globales (`max_fires`, `max_depth`) se mantienen como red de seguridad.

## Alternativas consideradas

- **Permitir ciclos en las aristas con un contador por célula:** el flujo queda implícito, es difícil de razonar y la condición de salida queda repartida entre varias células.
- **Recursión (una célula que se dispara a sí misma):** la profundidad crece con cada vuelta y choca con `max_depth`.
- **Bucles dentro de herramientas Python:** ocultan las decisiones a la traza y dejan al LLM fuera de la red.

## Consecuencias

- La iteración es explícita, acotada y visible en la traza.
- Una célula puede dispararse varias veces en una ejecución (una por ámbito); `RunResult.fired` puede contener repeticiones.
- `body` debe ser una célula existente; se valida al cargar.
