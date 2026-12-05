# Modelo local: Qwen3 8B y cómo configurarlo para que sea rápido

BrainContext usa un único modelo local para los dos roles (`lenguaje` y `codigo`): **Qwen3 8B cuantizado a IQ4_XS**. Esta guía explica cómo instalarlo y configurarlo para que quepa casi entero en una GPU de 6 GB. Decisión: [ADR 0043](adr/0043-qwen3-8b-modelo-unico.md). Medición: [sonda del 2026-12-05](mediciones/2026-12-05-sonda-qwen3-8b.md).

## El modelo

| | |
|---|---|
| Modelo | Qwen3 8B (Alibaba), versión *instruct* con razonamiento desactivable |
| Cuantización | IQ4_XS (unos 4,25 bits por peso), de [unsloth/Qwen3-8B-GGUF](https://huggingface.co/unsloth/Qwen3-8B-GGUF) |
| Tamaño en disco | 4,6 GB |
| Nombre en Ollama | `hf.co/unsloth/Qwen3-8B-GGUF:IQ4_XS` |
| Velocidad medida | 31–33 tokens por segundo de generación en una RTX 3060 Laptop de 6 GB |

## Por qué es rápido: las cinco piezas

La velocidad de generación de un modelo local depende sobre todo de que sus pesos estén en la VRAM: cada parte que queda en la RAM va varias veces más lenta. Todo lo que sigue sirve para que el modelo y su caché quepan en los ~5,5 GB que deja libres el escritorio.

### 1. Cuantización IQ4_XS
La versión por defecto de Ollama (`qwen3:8b`, Q4_K_M) ocupa 5,2 GB. IQ4_XS ocupa 4,6 GB con una pérdida de calidad muy pequeña frente a Q4_K_M. Bajar a 3 bits ahorraría más, pero se nota en el código.

### 2. Caché de la ventana en 8 bits
La caché de la ventana de contexto (caché KV) guarda las claves y los valores de cada token del prompt. Para Qwen3 8B ocupa unos 144 KB por token en 16 bits: **1,2 GB con 8192 tokens**. En 8 bits ocupa la mitad (**0,6 GB**), con una pérdida de calidad despreciable. Es una opción del servidor de Ollama y necesita la atención optimizada (*flash attention*):

```bash
sudo mkdir -p /etc/systemd/system/ollama.service.d && printf '[Service]\nEnvironment="OLLAMA_FLASH_ATTENTION=1"\nEnvironment="OLLAMA_KV_CACHE_TYPE=q8_0"\n' | sudo tee /etc/systemd/system/ollama.service.d/kv-cache.conf
```

```bash
sudo systemctl daemon-reload && sudo systemctl restart ollama
```

Comprobación:

```bash
systemctl show ollama -p Environment | tr ' ' '\n' | grep OLLAMA
```

Afecta a todos los modelos del servidor. Para deshacerlo, borra `/etc/systemd/system/ollama.service.d/kv-cache.conf` y repite el segundo comando.

### 3. Ventana de 8192 tokens en los dos roles
El prompt más largo de toda la escalera 1–8 es de unos 3500 tokens, y la respuesta está limitada a 4096 (`max_tokens`). Una ventana de 8192 basta. Con la de 32 768 que usaba antes el rol `codigo`, la caché sola ocuparía unos 2,4 GB en 8 bits, y el modelo no cabría. Se fija en `contexto` de `domains/dev_python/domain.json`.

### 4. Un solo modelo para los dos roles
Con dos modelos distintos, Ollama tiene que descargar uno y cargar el otro cada vez que cambia el rol, porque en 6 GB no caben los dos. Eso costaba entre 10 y 25 s por ejecución con modelos de 3–4B, y más con uno de 8B. Con un modelo único se carga una vez y se queda en memoria (`keep_alive` de 30 minutos en el cliente, [ADR 0039](adr/0039-funciones-pequenas-y-modelos-cargados.md)).

### 5. Sin razonamiento previo
Qwen3 puede «pensar» en un bloque `<think>` antes de responder, lo que multiplica los tokens generados. El cliente de BrainContext envía `think: false` en cada llamada; el razonamiento por pasos ya lo hace la red de células. La plantilla del GGUF de unsloth respeta esa opción (comprobado en la sonda: no aparece `<think>`).

## Instalación

```bash
ollama pull hf.co/unsloth/Qwen3-8B-GGUF:IQ4_XS
```

Configura la caché en 8 bits (pieza 2) y comprueba el reparto con el modelo cargado:

```bash
ollama ps
```

La columna `PROCESSOR` debería mostrar `100% GPU` o algo cercano. En la medición del 2026-12-05 salió `14%/86% CPU/GPU`, con 31–33 t/s.

## Si va lento

- **Mira `ollama ps`.** Si la parte de CPU sube del 15–20 %, algo está ocupando la VRAM.
- **Cierra lo que usa la GPU:** navegadores con aceleración por hardware, otras sesiones de Ollama o aplicaciones de escritorio pesadas. `nvidia-smi` muestra qué procesos la usan.
- **No abras el chat de Ollama con otro modelo durante una medición:** Ollama descargaría el modelo de la red para cargar el otro.
- **No subas la ventana** por encima de 8192 sin medir antes cuánto queda en la CPU.

## Probarlo en el chat

```bash
ollama run hf.co/unsloth/Qwen3-8B-GGUF:IQ4_XS --verbose
```

Dentro del chat, para que se comporte como en la red:

```
/set nothink
/set parameter num_ctx 8192
/set system Eres un programador experto en Python. Respondes con código completo y correcto, sin explicaciones innecesarias.
```

`--verbose` muestra la velocidad (`eval rate`) después de cada respuesta. El GGUF de Hugging Face no trae instrucción de sistema propia; sin `/set system`, el modelo puede responder como un asistente genérico.
