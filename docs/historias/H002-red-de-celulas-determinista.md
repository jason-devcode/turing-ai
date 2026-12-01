# H002 — Red de células determinista, como neuronas

- **Estado:** Hecha
- **Fecha:** 2026-12-01

## Dictado

> Como podemos hacer que sea lo mas determinista posible, estaba pensando en que el motor le ofrezca al LLM la mayor cantidad de herramientas posibles para comprobaciones, decisiones, heuristicas, etc, pero hay que tener en cuenta que el objetivo es que cada celula o la red de celulas dependerá del escenario que se esté trabajando, por ejemplo un dominio de negocio podría ser una red completa de celulas ya que el objetivo es que cada celula funcione como funciona una neurona en una red neuronal donde dependiendo del estado contextual y su propio contexto dispara determinadas acciones con conclusiones y toma informacion de su entorno

Acompañado del diagrama [red-de-celulas.png](../img/red-de-celulas.png): una célula transforma un contexto de entrada en una conclusión (estado contextual resultante), y una red parte de un nodo raíz y se bifurca mediante condiciones contextuales hacia otros nodos.

## Interpretación

- El objetivo es el **máximo determinismo**. La propuesta de dar más herramientas al LLM se reinterpreta: con modelos pequeños, más herramientas para elegir significa más errores. Las herramientas, comprobaciones, decisiones y heurísticas las **ejecuta el motor**; el LLM solo interviene donde hay que interpretar algo ambiguo ([ADR 0002](../adr/0002-el-llm-propone-el-motor-decide.md)).
- **Cada dominio de negocio es una red completa**, definida por configuración. El motor es genérico ([ADR 0004](../adr/0004-celulas-declarativas-y-dominios.md)).
- **Analogía con la neurona:** entradas (percepción del entorno y estado contextual), pesos y umbral (heurísticas con `score` y `threshold`), disparo (aristas con condiciones) y salida (facts y conclusiones).
- Los **rombos** del diagrama (condiciones contextuales) son condiciones evaluadas por el motor sobre los facts.

## Historias de usuario

### H002.1 — Decisiones deterministas

Como **diseñador de una red**, quiero que las rutas, comprobaciones y heurísticas las decida el motor, para que el resultado no dependa del azar del LLM.

- [x] Una red sin células `llm` es completamente determinista.
- [x] El LLM nunca elige la siguiente célula.

### H002.2 — Una red por dominio

Como **diseñador de una red**, quiero definir cada dominio de negocio como una red de células en ficheros de configuración, para no tocar el motor al cambiar de escenario.

- [x] Un dominio es un directorio con `domain.json`, `cells/` y, opcionalmente, `tools.py`.
- [x] El motor no contiene lógica de ningún dominio.

### H002.3 — Células que funcionan como neuronas

Como **diseñador de una red**, quiero que cada célula tome información de su entorno, evalúe su propio contexto y se dispare hacia otras células según el resultado, para modelar el razonamiento como una red neuronal.

- [x] Percepción del entorno (`sense`), heurísticas con pesos y umbral (`checks`) y disparo condicionado (`edges`).
- [x] Las condiciones del diagrama (rombos) se expresan como `when` en las aristas.

### H002.4 — Herramientas para comprobar y decidir

Como **diseñador de una red**, quiero un catálogo de herramientas para comprobaciones y heurísticas, ampliable por dominio, para no depender del LLM en lo que se puede calcular.

- [x] Herramientas incluidas en el motor y registro de herramientas propias por dominio.

## Trazabilidad

- [PRD 0001](../prd/0001-red-de-celulas-deterministas.md); ADRs [0002](../adr/0002-el-llm-propone-el-motor-decide.md), [0003](../adr/0003-estado-como-pizarra-de-facts.md), [0004](../adr/0004-celulas-declarativas-y-dominios.md), [0005](../adr/0005-llm-con-salida-por-esquema-y-cache.md).
- Código: `braincontext/`; dominios `domains/config_audit` y `domains/soporte_cliente`. Commit `0eeddbb`.
