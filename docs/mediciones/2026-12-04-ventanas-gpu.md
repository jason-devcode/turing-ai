# Ventana de contexto y memoria de la GPU por modelo

- **Fecha:** 2026-12-04
- **Equipo:** NVIDIA GeForce RTX 3060 Laptop GPU, 6144 MiB; Ollama 0.40.3
- **Script:** `workspace/scripts_caso/medir_ventanas.py` (carga cada modelo con una ventana `num_ctx` y lee `ollama ps`)
- **Relacionado con:** [H026](../historias/H026-diagnostico-peldano-8.md), [ADR 0039](../adr/0039-funciones-pequenas-y-modelos-cargados.md)

## Cada modelo por separado

| Modelo | Ventana | Memoria | Dónde se ejecuta | Carga |
|---|---|---|---|---|
| `qwen3:4b` | 4096 | 3,2 GB | 100 % GPU | 10,0 s |
| `qwen3:4b` | **8192** | **3,9 GB** | **100 % GPU** | 3,3 s |
| `qwen3:4b` | 16 384 | 5,4 GB | 23 % CPU / 77 % GPU | 4,7 s |
| `qwen3:4b` | 32 768 | 7,6 GB | 46 % CPU / 54 % GPU | 9,8 s |
| `qwen2.5-coder:3b` | 4096 | 2,2 GB | 100 % GPU | 4,2 s |
| `qwen2.5-coder:3b` | 8192 | 2,4 GB | 100 % GPU | 3,3 s |
| `qwen2.5-coder:3b` | 16 384 | 2,7 GB | 100 % GPU | 3,3 s |
| `qwen2.5-coder:3b` | **32 768** | **3,4 GB** | **100 % GPU** | 3,4 s |

(La primera carga, de 10 s, incluye leer el modelo del disco; las siguientes están en la caché del sistema.)

## Los dos a la vez

| `qwen3:4b` | `qwen2.5-coder:3b` | Resultado en `ollama ps` |
|---|---|---|
| 8192 | 8192 | solo queda `qwen2.5-coder:3b` |
| 8192 | 16 384 | solo queda `qwen2.5-coder:3b` |
| 16 384 | 16 384 | solo queda `qwen2.5-coder:3b` |

Los dos modelos **no caben a la vez** en 6 GB: al cargar el de código se descarga el de lenguaje. Cada cambio de rol supone una recarga de unos 3–10 s.

## Decisión

- `domains/dev_python/domain.json` → `"contexto": {"lenguaje": 8192, "codigo": 32768}`: la mayor ventana de cada modelo que se ejecuta entero en la GPU.
- La medición (`scripts/medir_estrategias.py`) informa del tiempo dedicado a cargar modelos, del prompt más largo y de las llamadas que no caben en la ventana.

## Sonda de tokens (mismo día)

El prompt real de implementar `main` del peldaño 8 (8636 caracteres) ocupa **2402 tokens**, tanto con la ventana por defecto (4096) como con 16 384: en ese caso no había recorte. Script: `workspace/scripts_caso/sonda_tokens.py`.
