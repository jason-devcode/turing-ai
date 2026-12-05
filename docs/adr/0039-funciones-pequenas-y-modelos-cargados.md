# ADR 0039 — Funciones pequeñas y modelos cargados en memoria

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Relacionado con:** [H026](../historias/H026-diagnostico-peldano-8.md), [ADR 0036](0036-cli-con-despachador-y-una-funcion-por-orden.md)

## Decisión

1. **Tamaño máximo de una función implementada:** 40 líneas de código (sin contar el docstring). Una implementación más larga se rechaza con un motivo concreto («divídela usando las funciones del sistema»), porque cuanto más larga es una función, peor la escribe y la corrige un modelo de 3B. El planificador pide funciones de una sola responsabilidad.
2. **Modelos cargados:** el cliente de Ollama pide mantener cada modelo cargado (`keep_alive`, 30 minutos) y registra cuánto tiempo se fue en cargarlo (`load_duration`). La medición informa del tiempo de carga, para saber cuánto del tiempo total es intercambio de modelos en la GPU.
3. **Presentación de la especificación:** se decide con el experimento E0–E3 de [H026](../historias/H026-diagnostico-peldano-8.md).
