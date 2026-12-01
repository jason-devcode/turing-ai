# BrainContext

**BrainContext** es un motor ligero en Python para ejecutar **redes de células contextuales**: nodos que, como neuronas, observan su entorno y el estado contextual, evalúan sus propias reglas y, según el resultado, **se disparan** hacia otras células dejando conclusiones.

Cada **dominio de negocio** es una red completa de células definida por configuración (JSON). El motor es genérico y no conoce ningún dominio.

La idea central es **el LLM propone, el motor decide**: todo lo que se puede decidir con reglas (rutas, comprobaciones, heurísticas, cuándo terminar) lo decide el motor de forma determinista. El LLM (local, vía **Ollama**) solo interviene donde hace falta interpretar algo ambiguo, como texto libre o intención, y siempre con una salida cerrada, validada y cacheada.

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
| 5 | `conclusion` | Plantilla de texto sobre los facts | Motor |
| 6 | `edges` | Se dispara hacia otras células según condiciones (`mode`: `all` o `first`) | Motor |
| 7 | `summary` | Plantilla evaluada **después** de que terminen las células hijas | Motor |

Equivalencia con una neurona: `sense` y `llm` son las **entradas**, `checks` con `score`/`threshold` son los **pesos y el umbral de activación**, `edges` es el **disparo** y los facts escritos son la **salida**.

La ejecución recorre la red en profundidad y en el orden declarado. Cada célula se dispara como máximo una vez por ejecución. → [ADR 0002](docs/adr/0002-el-llm-propone-el-motor-decide.md), [ADR 0004](docs/adr/0004-celulas-declarativas-y-dominios.md)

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

Las declara cada célula en `sense` y las ejecuta el motor. Incluidas: `read_constant`, `resolve_symbol`, `list_symbols`, `search_text` y `file_exists` (inspección de código por anclas simbólicas, sin números de línea y sin salir de `project_root`).

Un dominio añade las suyas en `tools.py`:

```python
def plazo_devolucion(ctx, categoria: str) -> int:
    """Días de plazo de devolución para una categoría de producto."""
    ...

def register(registry):
    registry.register("plazo_devolucion", plazo_devolucion)
```

### LLM: salida por esquema, validación y caché

Para las células con `llm`, el motor envía el esquema en el campo `format` de Ollama (`temperature=0`, `seed` fija), **valida** la respuesta, reintenta con los errores si no es válida y **cachea** la respuesta válida en `<dominio>/.brain_cache/llm.json`. Con los mismos datos de entrada, una re-ejecución da exactamente lo mismo sin llamar al modelo. → [ADR 0005](docs/adr/0005-llm-con-salida-por-esquema-y-cache.md)

### Validación al cargar

Al cargar un dominio se comprueba todo: claves desconocidas, ids duplicados, aristas hacia células inexistentes, herramientas no registradas y expresiones o plantillas inválidas. Una red inválida no se ejecuta y se informan todos los errores a la vez.

---

## Uso

Requisitos: Python 3.12+, sin dependencias externas. Ollama solo es necesario para dominios con células `llm` (por defecto `qwen2.5:7b`).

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
- `--model`, `--ollama-url`, `--entry`.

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
│   ├── tools.py              # Registro de herramientas e incluidas (inspección de código)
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
├── docs/
│   ├── prd/                  # Qué y por qué (Product Requirements Documents)
│   └── adr/                  # Decisiones de arquitectura (Architecture Decision Records)
└── tests/
```

### Crear un dominio nuevo

1. Crea `domains/<nombre>/domain.json` con `entry` (célula raíz), `facts` iniciales y, si inspecciona código, `project_root`.
2. Añade una célula por fichero en `domains/<nombre>/cells/`.
3. Si necesitas lógica que no cabe en una expresión (consultas, tablas, cálculos), regístrala como herramienta en `domains/<nombre>/tools.py`.
4. Valida con `python -m braincontext domains/<nombre> --validate`.

---

## Documentación de diseño

- [PRD 0001 — Red de células contextuales deterministas](docs/prd/0001-red-de-celulas-deterministas.md)
- [ADRs](docs/adr/README.md): registro de decisiones, *el LLM propone, el motor decide*, pizarra de facts, células declarativas y dominios, LLM con esquema y caché.

## Próximos pasos

- Votación entre varias respuestas del LLM en células críticas (marcar como `incierto` si no hay acuerdo).
- Tests de referencia por dominio a partir de la caché y de la traza.
- Ejecución de sub-redes (una célula que delega en otro dominio).
