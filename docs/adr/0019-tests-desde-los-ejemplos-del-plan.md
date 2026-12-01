# ADR 0019 — Tests generados desde los ejemplos del plan: una sola fuente de verdad

- **Estado:** Sustituido por [0023](0023-volver-a-tests-del-llm.md) como estrategia por defecto
- **Fecha:** 2026-12-01
- **Relacionado con:** [H014](../historias/H014-tests-desde-los-ejemplos-del-plan.md). Sustituye la fase 3 ("Tests primero", escritos por el LLM) del [ADR 0010](0010-construccion-guiada-por-tests.md) como mecanismo principal; el LLM queda como alternativa.

## Contexto

Con los tests escritos por el LLM, cada función tenía dos interpretaciones independientes de su comportamiento: la de sus tests y la de su implementación. En la ejecución de H013, la mayoría de los fallos restantes eran contradicciones entre ambas (`0.0 != 3.0`, IVA sobre bases distintas). El ciclo de corrección alternaba entre corregir el test y corregir la implementación sin converger, porque nada decidía cuál de los dos tenía razón.

## Decisión

1. **El plan es la única fuente de verdad del comportamiento.** Cada función trae ejemplos `nombre(args) -> resultado`.
2. **Análisis determinista de ejemplos** (en `validar_plan`):
   - Separadores admitidos: `->`, `→`, `=>` (se normalizan). Se divide por el último separador.
   - Izquierda: una expresión de llamada a la propia función, con argumentos posicionales o con nombre, **todos literales** (`ast.literal_eval`), y en número compatible con la firma.
   - Derecha: un valor literal (`21.0`, `True`, `[1, 2]`, `None`…) o el nombre de una excepción integrada (`ValueError`, `raises ValueError`, `lanza ValueError`).
   - Los ejemplos inválidos se descartan y se registran en `normalizaciones`. Si una función se queda sin ejemplos válidos, el plan se rechaza con un error que muestra el formato correcto.
3. **Generación de tests sin LLM** (herramienta `tests_desde_ejemplos`): un método `test_<función>_ejemplo_<n>` por ejemplo, con `assertEqual`, `assertAlmostEqual(…, places=6)` si el resultado es decimal, o `with self.assertRaises(Excepción)`.
4. **Inmutabilidad.** `aplicar_correccion` rechaza modificar un test `test_*_ejemplo_<n>`. Si falla, se corrige la implementación. `reparar` lo sabe por sus instrucciones.
5. **Alternativa con LLM.** Solo para funciones sin ejemplos válidos (no debería ocurrir con un plan validado), la red recurre a `escribir_test` como antes.

## Alternativas consideradas

- **Mantener los tests del LLM y añadir los del plan:** vuelve a haber dos fuentes de verdad y, con ellas, contradicciones.
- **Que el LLM elija qué corregir con más contexto:** no resuelve la ambigüedad de fondo; un 3B no puede arbitrarla de forma fiable.

## Consecuencias

- Menos llamadas al LLM (la fase de tests es determinista) y tests reproducibles.
- La cobertura depende de la calidad de los ejemplos del plan (de 1 a 3 por función). Las instrucciones del plan piden cubrir un caso normal, un caso límite y, si procede, un error.
- Un ejemplo incorrecto en el plan no se puede corregir en esta fase: la red termina por atasco en esa función. Validar los ejemplos contra las reglas de negocio queda como mejora futura.
