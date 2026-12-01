# ADR 0012 — Retroalimentación del ciclo de corrección

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H005](../historias/H005-contexto-retroalimentado-y-bloques-anclados.md). Amplía el [ADR 0010](0010-construccion-guiada-por-tests.md) (fase 5, corrección).

## Contexto

Primera ejecución real de `dev_python` con `qwen2.5-coder:7b` sobre el contexto de ejemplo (`ejemplos/descuentos.md`): plan válido, 9 de 9 funciones con tests e implementadas y red de negocio válida, pero el ciclo de corrección se atascó en **12 de 17 tests**. La traza mostró tres fallos de la red, no del modelo:

1. **El LLM no sabía qué línea fallaba.** Recibía `AssertionError: 75.0 != 85.0`, pero el test tenía 9 aserciones. "Corrigió" el test tres veces sin tocar la línea errónea.
2. **No sabía que su corrección no había servido.** El cambio se aplicaba, el mismo test seguía fallando y en la siguiente vuelta recibía exactamente el mismo contexto.
3. **Siempre se atacaba el primer fallo.** Los otros cuatro fallos (por ejemplo, una función llamada con un argumento de más) nunca se intentaron antes de que saltara el detector de atasco.

Además, ni la implementación ni la corrección veían las **reglas de negocio** del plan. Por ejemplo, la implementación no aplicaba el tope del 30 % de descuento porque esa regla nunca le llegó.

## Decisión

1. **Línea exacta del fallo.** `contexto_fallo` añade `linea_que_falla` (línea del test, tomada de la traza) y `linea_impl_que_falla` (línea de la implementación, si fue la que lanzó el error). Se pasan al LLM.
2. **Corrección sin efecto.** Si el último cambio se aplicó y el test al que iba dirigido sigue fallando (`compare_runs.still_failing`), `corregir` lo detecta (check `sin_efecto`) y lo añade a `correccion.descartados`: *"implementacion en X no arregló T (siguió fallando)"*. El LLM recibe esa lista con la instrucción de probar otra solución. Como cambia la entrada, cambia también la clave de la caché.
3. **Rotación de fallos.** `elegir_fallo` elige el fallo **menos intentado** (desempate por orden de aparición), según `correccion.historial`.
4. **Reglas de negocio visibles.** `escribir_test`, `implementar` y `reparar` reciben `plan.reglas`.
5. **Límites del bucle:** `max_iter` 8 y `patience` 3. Con la rotación, cada fallo tiene su oportunidad antes de declarar atasco.
6. **Robustez del transporte** (complementa el ADR 0005): un *timeout* o un error de conexión con el LLM cuenta como un intento fallido y no tumba la red; `num_predict` limita la longitud de la respuesta para cortar las generaciones desbocadas. La primera ejecución real se cayó por un *timeout* en una de esas generaciones.

## Alternativas consideradas

- **Pasar el traceback completo:** demasiado ruido para un modelo pequeño; la línea exacta y el mensaje bastan.
- **Corregir todos los fallos a la vez:** demasiado contexto; se mantiene uno por vuelta, pero rotando.
- **Revertir automáticamente las correcciones sin efecto:** a veces mejoran parte del test aunque no lo arreglen del todo; se mantienen y se informa de ellas.

## Consecuencias

- Las correcciones están mejor dirigidas y los reintentos son distintos entre sí, en lugar de repetir el mismo intento.
- El ciclo puede hacer hasta 8 vueltas (más tiempo en el peor caso), pero sigue acotado y con detección de atasco.
