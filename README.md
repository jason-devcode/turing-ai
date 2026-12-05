# BrainContext

**BrainContext** es un motor ligero en Python para ejecutar **redes de células contextuales**: nodos que, como neuronas, observan su entorno y el estado contextual, evalúan sus propias reglas y, según el resultado, **se disparan** hacia otras células dejando conclusiones.

Cada **dominio de negocio** es una red completa de células definida por configuración (JSON). El motor es genérico y no conoce ningún dominio.

La idea central es **el LLM propone, el motor decide**: todo lo que se puede decidir con reglas (rutas, comprobaciones, heurísticas, cuándo terminar) lo decide el motor de forma determinista. El LLM (local, vía **Ollama**) solo interviene donde hace falta interpretar algo ambiguo, como texto libre o intención, y siempre con una salida cerrada, validada y cacheada.

### Para qué: guiar a LLMs pequeños

Los modelos locales pequeños (como `qwen2.5-coder:3b`) manejan poco contexto y se enredan en tareas largas. BrainContext es una **red de reglas y contextos** que los guía: en lugar de un historial que crece, el contexto **se retroalimenta a través de las células**, es decir, de sus reglas, de sus relaciones con otras células y de los bloques de fichero que leen. Cada llamada al LLM recibe solo lo necesario para un paso pequeño y verificable. El objetivo es que, paso a paso, puedan construir **sistemas completos** y también las redes de células de esos sistemas. → [PRD 0002](docs/prd/0002-constructor-de-sistemas-con-llms-pequenos.md)

![Red de células contextuales](docs/img/red-de-celulas.png)

---

## Principio de funcionamiento

### El estado: una pizarra de facts

Una ejecución mantiene un diccionario plano de **facts** (`clave → valor JSON`). Las claves usan puntos como espacio de nombres (`config.MAX_RETRIES`, `regla_retries.ok`). Las células leen y escriben facts; las conclusiones de texto son solo una vista de esos datos y se **acumulan**, nunca se sobrescriben. → [ADR 0003](docs/adr/0003-estado-como-pizarra-de-facts.md)

### Una célula, por capas

Cada célula es un JSON. El motor ejecuta sus secciones siempre en este orden:

| Orden | Sección | Qué hace | Quién decide |
|---|---|---|---|
| 1 | `sense` | Percibe el entorno: ejecuta herramientas declaradas y guarda el resultado como facts | Motor |
| 2 | `llm` | Interpreta algo ambiguo con una salida por esquema (`enum`, `type`…) | LLM, validado por el motor |
| 3 | `checks` | Reglas (`expr`) o heurísticas con pesos y umbral (`score` + `threshold`) | Motor |
| 4 | `writes` | Deriva facts nuevos con expresiones | Motor |
| 5 | `act` | Acciones con efectos (escribir ficheros, ejecutar tests), con condición opcional | Motor |
| 6 | `foreach` | Ejecuta una sub-red por cada elemento de una lista | Motor |
| 7 | `loop` | Repite una sub-red hasta una condición, con máximo de vueltas y detección de atasco | Motor |
| 8 | `conclusion` | Plantilla de texto sobre los facts | Motor |
| 9 | `edges` | Se dispara hacia otras células según condiciones (`mode`: `all` o `first`) | Motor |
| 10 | `summary` | Plantilla evaluada **después** de que terminen las células hijas | Motor |

Equivalencia con una neurona: `sense` y `llm` son las **entradas**, `checks` con `score`/`threshold` son los **pesos y el umbral de activación**, `edges` es el **disparo** y los facts escritos son la **salida**.

La ejecución recorre la red en profundidad y en el orden declarado. Cada célula se dispara como máximo una vez por ejecución; la única forma de repetir es `loop` o `foreach`, donde cada vuelta abre un ámbito nuevo ([ADR 0006](docs/adr/0006-iteracion-loop-y-foreach.md)). → [ADR 0002](docs/adr/0002-el-llm-propone-el-motor-decide.md), [ADR 0004](docs/adr/0004-celulas-declarativas-y-dominios.md)

### Ejemplo: una regla determinista

```json
{
  "id": "regla_retries",
  "sense": [
    { "tool": "read_constant", "args": { "file_path": "{objetivo.fichero}", "symbol": "MAX_RETRIES" }, "as": "config.MAX_RETRIES" }
  ],
  "checks": [ { "id": "ok", "expr": "config.MAX_RETRIES == 3" } ],
  "conclusion": "MAX_RETRIES = {config.MAX_RETRIES} (esperado == 3): {'cumple' if regla_retries.ok else 'NO cumple'}."
}
```

### Ejemplo: interpretación con LLM y bifurcación

```json
{
  "id": "recepcion_ticket",
  "llm": {
    "instructions": "Clasifica la intención principal del ticket…",
    "inputs": ["ticket.texto"],
    "output": {
      "intencion": { "type": "string", "enum": ["devolucion", "incidencia_entrega", "consulta_producto", "otro"] },
      "urgente": { "type": "boolean" }
    }
  },
  "checks": [
    { "id": "prioridad_alta", "threshold": 0.5, "score": [
      { "when": "recepcion_ticket.urgente", "weight": 0.6 },
      { "when": "ticket.dias_desde_compra <= 2", "weight": 0.3 }
    ] }
  ],
  "edges": { "mode": "first", "to": [
    { "when": "recepcion_ticket.intencion == 'devolucion'", "next": "evaluar_devolucion" },
    { "when": "recepcion_ticket.intencion == 'incidencia_entrega'", "next": "incidencia_entrega" },
    { "next": "atencion_general" }
  ] }
}
```

El LLM solo produce `intencion` y `urgente`, que se guardan como facts. La ruta la eligen las condiciones de `edges`, que evalúa el motor.

### Lenguaje de expresiones

Condiciones, `writes`, argumentos de herramientas y plantillas (`{...}`) usan un subconjunto **seguro** de las expresiones de Python, evaluado con `ast` y una lista blanca (sin `eval`):

- Nombres con puntos = claves de facts: `regla.ok`, `config.MAX_RETRIES`.
- Literales (también `true`/`false`/`null`), `== != < <= > >= in not in`, `and or not`, `+ - * / // %`, `a if c else b`, listas e índices.
- Funciones: `len all any sum min max abs round str int float bool sorted`, más `has('clave')` y `get('clave', defecto)`.
- Un fact inexistente en una condición cuenta como **no cumplida**; en un check da `null`; en una plantilla se muestra `?`. Todo queda en la traza.

### Herramientas

Las declara cada célula en `sense` o `act` y las ejecuta el motor. Incluidas (todas confinadas a `project_root`):

| Herramienta | Efecto | Qué hace |
|---|---|---|
| `outline`, `read_block`, `find_blocks` | lectura | Índice de bloques, un bloque por referencia, bloques que mencionan un nombre |
| `read_constant`, `resolve_symbol`, `list_symbols`, `search_text`, `read_file`, `file_exists`, `check_python` | lectura | Inspección de código y texto |
| `compare_runs` | lectura | Compara dos ejecuciones de tests: arreglados, rotos (regresión) y que siguen fallando |
| `make_dirs`, `write_file`, `replace_block`, `insert_block`, `ensure_imports` | `write` | Crear y editar ficheros por bloques, con hash esperado y comprobación de sintaxis |
| `run_tests` | `exec` | Ejecuta `unittest` en un subproceso, con un directorio de trabajo temporal aislado (un test nunca toca los ficheros del proyecto), y devuelve los fallos con su fichero y bloque |

Las herramientas con efectos devuelven `{"ok": false, "error": ...}` en vez de fallar, para que la red decida qué hacer. Toda edición de código Python se valida con **ruff** (errores de sintaxis y de pyflakes en el bloque editado; los imports no usados se eliminan solos) y comprobando que el módulo se importa; si algo falla, el fichero se restaura y el error de la herramienta estándar se devuelve al LLM.

Un dominio añade las suyas en `tools.py`:

```python
def plazo_devolucion(ctx, categoria: str) -> int:
    """Días de plazo de devolución para una categoría de producto."""
    ...

def register(registry):
    registry.register("plazo_devolucion", plazo_devolucion)
```

### LLM: salida por esquema, validación y caché

Para las células con `llm`, el motor envía el esquema en el campo `format` de Ollama (`temperature=0`, `seed` fija), **valida** la respuesta, reintenta con los errores si no es válida y **cachea** la respuesta válida en `<dominio>/.brain_cache/llm.json`. Con los mismos datos de entrada, una re-ejecución da exactamente lo mismo sin llamar al modelo. Un fallo de comunicación (timeout o conexión) cuenta como un intento fallido más, y la longitud de la respuesta está limitada (`num_predict`) para cortar generaciones desbocadas: la red nunca se cae por el LLM. → [ADR 0005](docs/adr/0005-llm-con-salida-por-esquema-y-cache.md)

Las células que **escriben código** no usan JSON: declaran un campo `{"type": "code"}` y el modelo responde con texto, con líneas `campo: valor` para los metadatos y un bloque ```python con el código. Así se evitan el doble escape y los formatos artificiales que hacen fallar a los modelos pequeños. Los datos se les presentan como una ficha con etiquetas en lenguaje natural (`nombre`, `firma`, `ejemplos`), sin claves internas como `fn.nombre` que el modelo acabe copiando al código. → [ADR 0031](docs/adr/0031-codigo-fuera-del-json.md)

### Bloques anclados

Para que un LLM pequeño lea y modifique **solo lo necesario**, los ficheros se dividen en **bloques**: funciones, métodos, clases, imports y asignaciones en Python; secciones y bloques de código en Markdown; párrafos en texto. Cada bloque se identifica por su **ruta** (`Carrito.agregar`, `Requisitos/Reglas`), su **firma** y un **hash** de su contenido. Los números de línea son solo informativos, porque cambian con cada edición.

- Si la ruta ya no existe, el bloque se busca por hash, firma, nombre y similitud, y se informa de cómo se encontró.
- Una edición recibe el hash esperado y **se rechaza si el bloque cambió** desde que se leyó.
- Una edición que rompe la sintaxis de un fichero Python no se escribe.

→ [ADR 0007](docs/adr/0007-bloques-anclados.md)

### Acciones con efectos y permisos

Escribir ficheros y ejecutar tests son acciones (`act`) que el dominio debe permitir en `domain.json` (`"permissions": {"write": true, "exec": true}`). Se comprueba al cargar y todo queda confinado a `project_root`. Los tests se ejecutan en un subproceso local con límite de tiempo y entorno mínimo. **No es un aislamiento real:** el código generado corre con los permisos del usuario. → [ADR 0008](docs/adr/0008-acciones-con-efectos-y-permisos.md)

### Modelos por rol

Cada tarea la hace el modelo más adecuado. Un dominio declara roles de modelo y cada célula `llm` indica el suyo con `"role"` ([ADR 0013](docs/adr/0013-modelos-por-rol.md)):

```json
"model": "hf.co/unsloth/Qwen3-8B-GGUF:IQ4_XS",
"models": { "lenguaje": "hf.co/unsloth/Qwen3-8B-GGUF:IQ4_XS", "codigo": "hf.co/unsloth/Qwen3-8B-GGUF:IQ4_XS" },
"max_tokens": { "lenguaje": 4096, "codigo": 4096 },
"contexto": { "lenguaje": 8192, "codigo": 8192 }
```

`max_tokens` limita la longitud de respuesta de cada rol y `contexto`, su ventana (`num_ctx` de Ollama). `max_tokens` sirve para cortar antes las generaciones desbocadas. El cliente de Ollama desactiva el razonamiento previo («thinking») de modelos como `qwen3`, que con salida JSON agota los tokens pensando y devuelve el contenido vacío. El razonamiento por pasos ya lo da la red de células.

Hoy los dos roles usan el mismo modelo, **Qwen3 8B en IQ4_XS**, para no cambiar de modelo en la GPU entre roles ([ADR 0043](docs/adr/0043-qwen3-8b-modelo-unico.md)). Para que sea rápido en una GPU de 6 GB hace falta configurar Ollama con la caché de la ventana en 8 bits: los pasos están en la [guía del modelo local](docs/modelo-local.md). Los modelos salen de mediciones ([H024](docs/historias/H024-modelos-de-4b.md), [H027](docs/historias/H027-modelos-mas-pequenos.md)); la lista de candidatos por probar está en [docs/modelos-candidatos.md](docs/modelos-candidatos.md).

En `dev_python`, el modelo general (`lenguaje`) entiende el contexto, hace el plan y redacta las reglas de negocio, y el modelo de código (`codigo`) escribe los tests, implementa y corrige. Cualquier rol se puede cambiar desde la CLI con `--role-model rol=modelo`.

Además, lo que el motor puede arreglar de forma determinista (por ejemplo, tildes en identificadores) lo arregla él y lo registra, en lugar de gastar reintentos del LLM ([ADR 0014](docs/adr/0014-normalizacion-determinista-antes-que-reintento.md)).

### Validación al cargar

Al cargar un dominio se comprueba todo: claves desconocidas, ids duplicados, aristas hacia células inexistentes, herramientas no registradas y expresiones o plantillas inválidas. Una red inválida no se ejecuta y se informan todos los errores a la vez.

---

## Construir sistemas: dominio `dev_python`

Red que guía a un modelo local pequeño (Qwen3 8B, en los roles de lenguaje y de código; antes `qwen3:4b` y `qwen2.5-coder:3b`) para construir un proyecto Python a partir de un contexto (requisitos en Markdown). → [ADR 0010](docs/adr/0010-construccion-guiada-por-tests.md), [ADR 0011](docs/adr/0011-generacion-de-redes-de-celulas.md)

```text
contexto ─► plan (loop hasta válido; revisión opcional) ─► estructura con stubs ─► tests primero (foreach función)
        ─► implementación por bloque (foreach función) ─► corrección (loop hasta tests en verde, con detección de atasco)
        ─► red de negocio del proyecto (foreach regla) ─► informe
```

- El **plan** divide el sistema en módulos y funciones pequeñas, y separa el **núcleo de cálculo** de los **bordes de entrada y salida** (ficheros, consola, red). Para cada función de cálculo indica **qué devuelve y en qué unidades**, y para cada una de entrada y salida, **su efecto**: qué lee o escribe y dónde. Es el contrato que comparten tests e implementación ([ADR 0017](docs/adr/0017-contrato-de-retorno-en-el-plan.md), [ADR 0030](docs/adr/0030-nucleo-puro-y-bordes-de-entrada-salida.md)). Una herramienta lo valida y, si no es válido, devuelve los errores al LLM.
- Una **revisión del plan** compara cada función con el contexto (parámetros que faltan, unidades, contradicciones) y devuelve los problemas al planificador. Aconseja, pero no bloquea: si tras 3 intentos sigue habiendo problemas, se construye con el último plan válido ([ADR 0025](docs/adr/0025-revision-del-plan.md)). Con un revisor de 3B la medición no mostró mejora (77,8 % frente a 80,1 % y más lenta), así que está **desactivada por defecto**; se activa con `--set estrategia.revision=si` ([ADR 0026](docs/adr/0026-revision-desactivada-por-defecto.md)).
- La **estructura** se crea de forma determinista, con stubs de cada función que sirven de anclajes.
- Los **tests se escriben antes** que la implementación: los escribe el modelo de código a partir del contrato de esa función (firma, descripción, `devuelve` o `efecto`, y ejemplos), que es su única fuente de verdad ([ADR 0023](docs/adr/0023-volver-a-tests-del-llm.md), [ADR 0031](docs/adr/0031-codigo-fuera-del-json.md)). Las funciones de entrada y salida se prueban con ficheros temporales. Si los tests de una función no se pueden insertar, la red lo registra y lo dice en el resultado, y la medición la cuenta como no probada. Se probó a generarlos sin LLM desde los ejemplos del plan (ADRs 0019–0022), pero con un modelo general de 3B los ejemplos no eran fiables.
- Cada **implementación y corrección** sustituye un solo bloque. El LLM recibe solo ese bloque, sus tests, el error anterior y un **catálogo** de una línea por cada función del sistema (import, firma y qué devuelve). El motor añade los imports entre módulos y rechaza las funciones que redefinen otras del sistema ([ADR 0018](docs/adr/0018-catalogo-de-funciones-e-imports-automaticos.md)).
- En cada vuelta de corrección se comparan los tests con la vuelta anterior; si una corrección **rompe** tests que pasaban, se revierte.
- El LLM recibe la **línea exacta** que falla y las **reglas de negocio**. Si una corrección se aplica pero el test sigue fallando, se le avisa para que pruebe otra cosa, y los fallos se **rotan** en lugar de insistir siempre en el primero ([ADR 0012](docs/adr/0012-retroalimentacion-del-ciclo-de-correccion.md)).
- Las salidas del modelo de código se acotan (máximo 3 tests por función y longitud máxima por rol) y la corrección ataca primero la **función con más tests fallando**, mostrando al LLM los fallos relacionados ([ADR 0015](docs/adr/0015-acotar-salidas-y-priorizar-correcciones.md)). El atasco solo se declara cuando ya se han intentado todas las funciones que fallan ([ADR 0016](docs/adr/0016-atasco-por-grupos-sin-intentar.md)), y las comparaciones de decimales con `assertEqual` se convierten en `assertAlmostEqual`.
- La **red de negocio** del proyecto: el LLM escribe solo la condición y los textos de cada regla, y el motor monta las células, las valida y ejecuta la red.

Uso:

```bash
python -m braincontext domains/dev_python --project-root workspace/descuentos --set contexto.texto=@domains/dev_python/ejemplos/descuentos.md --trace
```

Para comparar **estrategias** de forma justa, con el plan fijo y varias repeticiones con semillas distintas ([ADR 0024](docs/adr/0024-medicion-con-plan-fijo.md)):

```bash
python scripts/medir_estrategias.py --context domains/dev_python/ejemplos/descuentos.md --estrategias llm ejemplos --repeticiones 3
```

La estrategia de tests también se puede elegir en una ejecución normal con `--set estrategia.tests=ejemplos` (por defecto, `llm`).

Para comparar modelos con el mismo contexto ([H008](docs/historias/H008-comparar-modelos.md)):

```bash
python scripts/comparar_modelos.py --context domains/dev_python/ejemplos/descuentos.md --models qwen2.5-coder:3b qwen2.5:3b --no-cache
```

---

## Uso

Requisitos: Python 3.12+ y un entorno virtual creado con **virtualenv** con las dependencias de `requirements.txt`. El motor (`braincontext`) no tiene dependencias propias; las herramientas de edición de código (dominio `dev_python`) exigen **ruff**, que valida el código generado ([ADR 0029](docs/adr/0029-validacion-con-herramientas-estandar.md)). Ollama solo es necesario para dominios con células `llm`; para el modelo que usa `dev_python` y su configuración, ver la [guía del modelo local](docs/modelo-local.md).

```bash
python -m virtualenv env
```

```bash
env/bin/pip install -r requirements.txt
```

```bash
python -m braincontext domains/config_audit
```

```text
[router_reglas] Auditando config.py.
[regla_retries] MAX_RETRIES = 5 (esperado == 3): NO cumple.
[regla_timeout] TIMEOUT_SEC = 10 (esperado <= 15): cumple.
[router_reglas] Reglas incumplidas: 1 de 2.
```

Opciones útiles:

```bash
python -m braincontext domains/soporte_cliente --trace
python -m braincontext domains/soporte_cliente --set 'ticket.texto=Mi pedido no ha llegado' --set ticket.dias_desde_compra=21
python -m braincontext domains/config_audit --json
python -m braincontext domains/soporte_cliente --validate
```

- `--set clave=valor`: fact inicial (se interpreta como JSON si es posible).
- `--trace`: traza en vivo de disparos, facts, condiciones y respuestas del LLM.
- `--json`: resultado completo (facts, conclusiones, células disparadas, errores y traza).
- `--no-cache`: ignora la caché del LLM.
- `--model` (modelo por defecto), `--role-model rol=modelo` (modelo de un rol, repetible), `--ollama-url`, `--entry`, `--project-root`.

Desde Python:

```python
from braincontext import Engine, LlmCache, OllamaClient, load_domain

domain = load_domain("domains/soporte_cliente")
engine = Engine(domain, llm=OllamaClient(), cache=LlmCache(domain.root / ".brain_cache" / "llm.json"))
result = engine.run({"ticket.texto": "Quiero devolver la mesa"})
print(result.report())
```

Tests:

```bash
python -m unittest discover -s tests -t .
```

---

## Estructura del proyecto

```text
BrainContext/
├── braincontext/             # Motor genérico (no conoce ningún dominio)
│   ├── engine.py             # Ejecución de la red: capas de cada célula, disparos, traza
│   ├── spec.py               # Carga y validación de dominios y células
│   ├── expr.py               # Lenguaje de expresiones y plantillas seguro
│   ├── tools.py              # Registro de herramientas (con su efecto) e inspección de código
│   ├── blocks.py             # Bloques anclados: dividir, localizar y editar ficheros
│   ├── codetools.py          # Herramientas de bloques, escritura y ejecución de tests
│   ├── llm.py                # Cliente Ollama, esquema, validación, reintentos y caché
│   └── __main__.py           # CLI
├── domains/
│   ├── config_audit/         # Red 100% determinista: reglas sobre config.py
│   │   ├── domain.json
│   │   ├── cells/
│   │   └── fixtures/config.py
│   └── soporte_cliente/      # Red con una célula LLM de interpretación y ramas por reglas
│       ├── domain.json
│       ├── tools.py          # Herramienta propia: plazo_devolucion
│       └── cells/
│   └── dev_python/           # Red que construye proyectos Python y sus redes de negocio
│       ├── domain.json       # permisos write/exec y modelos por rol (lenguaje, codigo)
│       ├── tools.py          # validar plan, stubs, insertar tests, implementar, corregir, generar red
│       ├── cells/            # 22 células: fases, bucles y correcciones
│       └── ejemplos/         # contextos de ejemplo
├── docs/
│   ├── historias/            # Requisitos tal como se dictaron + interpretación (historias de usuario)
│   ├── prd/                  # Qué y por qué (Product Requirements Documents)
│   └── adr/                  # Decisiones de arquitectura (Architecture Decision Records)
├── workspace/                # Proyectos generados (no versionado)
└── tests/
```

### Crear un dominio nuevo

1. Crea `domains/<nombre>/domain.json` con `entry` (célula raíz), `facts` iniciales y, si inspecciona código, `project_root`.
2. Añade una célula por fichero en `domains/<nombre>/cells/`.
3. Si necesitas lógica que no cabe en una expresión (consultas, tablas, cálculos), regístrala como herramienta en `domains/<nombre>/tools.py`.
4. Valida con `python -m braincontext domains/<nombre> --validate`.

---

## Documentación de diseño

El orden de trabajo es: **historia → PRD → ADRs → README → código**.

- [Mediciones](docs/mediciones/README.md): mediciones guardadas con su fecha, su método y sus datos.
- [Pendiente](docs/PENDIENTE.md): estado actual del trabajo, problemas abiertos y siguientes pasos.
- [Historias](docs/historias/README.md): cada requisito tal como se dictó, cómo se interpretó y sus criterios de aceptación.
- [PRD 0001 — Red de células contextuales deterministas](docs/prd/0001-red-de-celulas-deterministas.md) (implementado).
- [PRD 0002 — Constructor de sistemas con LLMs pequeños](docs/prd/0002-constructor-de-sistemas-con-llms-pequenos.md) (implementado).
- [ADRs](docs/adr/README.md): *el LLM propone, el motor decide*, pizarra de facts, células declarativas, LLM con esquema y caché, iteración, bloques anclados, acciones con efectos, contexto retroalimentado, construcción guiada por tests y generación de redes.

## Próximos pasos

- Votación entre varias respuestas del LLM en células críticas (marcar como `incierto` si no hay acuerdo).
- Ejecución de sub-redes (una célula que delega en otro dominio).
- Ejecución de tests en contenedor como alternativa al subproceso local.
