# ADR 0004 — Células declarativas y dominios como paquetes

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0001](../prd/0001-red-de-celulas-deterministas.md), [ADR 0002](0002-el-llm-propone-el-motor-decide.md), [ADR 0003](0003-estado-como-pizarra-de-facts.md)

## Contexto

Cada escenario o dominio de negocio será una red distinta. El motor no debe contener lógica de ningún dominio, y una red debe poder revisarse y versionarse sin leer código.

## Decisión

### Dominio

Un dominio es un directorio:

```text
domains/<dominio>/
├── domain.json     # entrada de la red, facts iniciales, raíz del proyecto a inspeccionar
├── cells/*.json    # una célula por fichero
└── tools.py        # opcional: herramientas propias del dominio
```

`tools.py` expone `register(registry)` y registra funciones con `registry.register(nombre, función)`. Las células solo pueden usar herramientas registradas (las incluidas en el motor más las del dominio).

### Célula

Una célula es un JSON con estas secciones, todas opcionales salvo `id`, y que el motor ejecuta **en este orden**:

1. `sense`: herramientas a ejecutar y fact donde se guarda su resultado.
2. `llm`: interpretación con salida por esquema (ADR 0005).
3. `checks`: reglas (`expr`) o heurísticas con pesos (`score` + `threshold`), el equivalente a pesos y umbral de activación de una neurona.
4. `writes`: facts derivados.
5. `conclusion`: plantilla de texto.
6. `edges`: disparos hacia otras células, con `when` opcional; `mode` `all` (por defecto) o `first`.
7. `summary`: plantilla evaluada **después** de que terminen las células disparadas (para que una célula agregue los resultados de sus hijas).

La ejecución es en profundidad y en el orden declarado. Cada célula se dispara como máximo una vez por ejecución.

### Lenguaje de expresiones

Condiciones, `writes`, argumentos de herramientas y plantillas (`{...}`) usan un subconjunto seguro de la sintaxis de expresiones de Python, evaluado con `ast` y una lista blanca: literales, comparaciones, `and`/`or`/`not`, aritmética, `x if c else y`, listas, índices y un conjunto cerrado de funciones (`len`, `all`, `any`, `sum`, `min`, `max`, `abs`, `round`, `str`, `int`, `float`, `bool`, `has`, `get`). Los nombres con puntos se resuelven como claves de facts. No hay `eval`, ni atributos de objetos, ni llamadas arbitrarias.

### Validación al cargar

Al cargar un dominio se valida todo: claves desconocidas, ids duplicados, aristas hacia células inexistentes, herramientas no registradas y expresiones que no se pueden analizar. Una red inválida no se ejecuta.

## Alternativas consideradas

- **Células como clases Python:** más potentes, pero mezclan la lógica del dominio con código y no se pueden revisar como configuración. El código propio del dominio queda limitado a `tools.py`.
- **YAML en vez de JSON:** más legible, pero añade una dependencia; JSON basta por ahora.
- **Usar `eval` de Python con un entorno restringido:** no es seguro y permite expresiones con efectos secundarios.
- **Un motor de reglas externo (por ejemplo, Rete):** demasiado para el tamaño actual del proyecto.

## Consecuencias

- Añadir un dominio no requiere tocar el motor.
- El lenguaje de expresiones es deliberadamente limitado; lo que no quepa en él va como herramienta en `tools.py`.
- Las redes deben ser grafos sin ciclos efectivos (una célula no se vuelve a disparar).
