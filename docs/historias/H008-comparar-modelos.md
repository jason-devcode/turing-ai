# H008 — Comparar resultados con un modelo más pequeño y rápido

- **Estado:** Pendiente
- **Fecha:** 2026-12-01
- **Depende de:** [H004](H004-red-que-escribe-codigo-python.md), [H005](H005-contexto-retroalimentado-y-bloques-anclados.md)

## Dictado

> Cuando termine probaremos con un modelo mas pequeño y rapido para comparar resultados

## Interpretación

Cuando termine la ejecución real de `dev_python` con `qwen2.5-coder:7b`, se repetirá la misma construcción (mismo contexto de ejemplo) con un modelo más pequeño y rápido, y se compararán los resultados.

El propósito del proyecto ([H005](H005-contexto-retroalimentado-y-bloques-anclados.md)) es que la red compense las limitaciones de los modelos pequeños. Esta comparación mide cuánto lo consigue: si con un modelo más pequeño la red sigue llegando a un proyecto funcional, aunque necesite más reintentos, la red está aportando el valor esperado.

**Suposiciones:**

- **Modelo candidato:** `qwen2.5:3b`, que ya está instalado. No está especializado en código. Las alternativas especializadas en código (`qwen2.5-coder:3b` o `qwen2.5-coder:1.5b`) requieren descargarlas con Ollama, y eso necesita la aprobación del usuario.
- Cada modelo construye en su propio directorio (`workspace/<proyecto>-<modelo>`). La caché del LLM ya distingue entre modelos, porque el nombre del modelo forma parte de la clave.
- **Métricas que se comparan:** tiempo total, llamadas al LLM, intentos fallidos (JSON inválido o respuesta rechazada por las herramientas), atascos detectados, tests que pasan, funciones implementadas y reglas de negocio generadas.

### Aclaración posterior

> El de 7b no lo ejecutaremos mas, se tarda demasiado

- Se descargó `qwen2.5-coder:3b` (a petición del usuario) y pasa a ser el modelo de las pruebas.
- `qwen2.5-coder:7b` no se vuelve a ejecutar. Su referencia es la ejecución real ya hecha, con la red anterior al [ADR 0012](../adr/0012-retroalimentacion-del-ciclo-de-correccion.md): plan válido, 9/9 funciones con tests e implementadas, **12/17 tests en verde** (atasco en la corrección) y red de negocio válida con 6 reglas.
- La comparación no es del todo homogénea: el 3B se ejecuta con la red mejorada (ADR 0012) y el 7B se ejecutó con la anterior.

## Historias de usuario

### H008.1 — Misma construcción con otro modelo

Como **usuario**, quiero lanzar la misma red con otro modelo sin tocar el dominio, para comparar modelos en igualdad de condiciones.

- [ ] `--model` sobrescribe el modelo del dominio (ya disponible).
- [ ] Cada ejecución usa su propio `--project-root` y no se pisan.

### H008.2 — Métricas comparables

Como **usuario**, quiero un resumen con las mismas métricas para cada ejecución, para comparar los resultados de un vistazo.

- [ ] Las métricas se obtienen del resultado de la ejecución (`--json`): facts finales, traza y errores.
- [ ] Tabla comparativa: tiempo, llamadas al LLM, intentos fallidos, atascos, tests en verde, funciones implementadas y reglas generadas.

## Trazabilidad

- [PRD 0002](../prd/0002-constructor-de-sistemas-con-llms-pequenos.md) (objetivo: construir sistemas con LLMs pequeños).
