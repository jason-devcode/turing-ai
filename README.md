# BrainContext

**BrainContext** es un motor ligero en Python para ejecutar redes de nodos de inferencia (**células**) conectados mediante el paso de **conclusiones operativas** (enfoque estilo silogismo), en lugar de arrastrar un historial largo y monolítico de conversación.

Está diseñado para iterar con modelos locales pequeños a través de **Ollama** (por ejemplo `qwen2.5:3b`) e inspeccionar código fuente mediante **anclas simbólicas** (archivo + nombre de símbolo) sin depender de números de línea frágiles.

---

## Principio de funcionamiento

En lugar de acumular mensajes previos, cada célula recibe una conclusión entrante (premisa menor), la combina con su contexto local (premisa mayor) y emite una **nueva conclusión** comprimida y verificable junto con una operación de control (`next`, `call`, `return`, `emit`, `halt` o herramientas de inspección).

* **Células puras (`"type": "pure"`):** aplican reglas, lógica o criterios de negocio sin acceder a archivos del proyecto.
* **Células técnicas (`"type": "technical"`):** inspeccionan el código del proyecto mediante herramientas simbólicas y contrastan lo encontrado contra la conclusión entrante.

---

## Estructura del proyecto

```text
BrainContext/
├── brain_engine.py       # Motor de ejecución, herramientas de repo, cliente Ollama y trazas
├── config.py             # Archivo de ejemplo inspeccionado por el escenario Hello World
├── README.md             # Documentación del proyecto
└── cells/
    ├── regla_limite.json # Célula pura de ejemplo
    └── check_config.json # Célula técnica de ejemplo con ancla simbólica
