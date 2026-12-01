# PRD 0001 — Red de células contextuales deterministas

- **Estado:** Implementado
- **Fecha:** 2026-12-01
- **Historias:** [H001](../historias/H001-no-determinismo-de-las-reglas.md), [H002](../historias/H002-red-de-celulas-determinista.md), [H003](../historias/H003-documentar-e-implementar-el-diseno.md)
- **ADRs relacionados:** [0002](../adr/0002-el-llm-propone-el-motor-decide.md), [0003](../adr/0003-estado-como-pizarra-de-facts.md), [0004](../adr/0004-celulas-declarativas-y-dominios.md), [0005](../adr/0005-llm-con-salida-por-esquema-y-cache.md)

## Problema

En la primera versión, cada célula delegaba en el LLM todo su trabajo: elegir la siguiente célula, comparar valores, decidir cuándo terminar y redactar la conclusión. El estado era un único texto (`conclusion`) que cada célula sobrescribía.

Consecuencias observadas con `qwen2.5:7b`:

- **No determinismo:** dos ejecuciones iguales siguen caminos distintos, aunque se use `temperature=0` y una semilla fija.
- **Pérdida de información:** en el escenario de `config.py` se evaluaban dos reglas, pero la conclusión final solo mencionaba la última.
- **Lógica del dominio dentro del motor:** hacían falta excepciones escritas a mano (`RULE_SYMBOL_HINTS`, validaciones específicas de `check_config`).

## Visión

Una red de **células contextuales** que funciona como una red neuronal: cada célula observa su entorno y el estado contextual, evalúa sus propias reglas y, según el resultado, **se dispara** hacia otras células dejando conclusiones en el estado.

![Red de células](../img/red-de-celulas.png)

Cada **dominio de negocio** es una red completa de células definida por configuración. El motor es genérico y no conoce ningún dominio.

## Objetivos

1. **Determinismo por defecto:** una red sin células de interpretación produce siempre el mismo resultado (mismos datos, mismo camino, mismo texto).
2. **El LLM solo donde hace falta interpretar:** texto libre, intención, ambigüedad. Siempre con salida cerrada (esquema JSON / valores enumerados) y validada.
3. **Reproducibilidad de lo no determinista:** cada respuesta del LLM se guarda y una re-ejecución con los mismos datos devuelve exactamente lo mismo.
4. **Redes por dominio sin tocar el motor:** un dominio aporta sus células (JSON) y, si lo necesita, sus propias herramientas (Python).
5. **Trazabilidad:** cada disparo, comprobación, herramienta y respuesta del LLM queda en una traza consultable.
6. **Fallo temprano:** una red mal definida (célula inexistente, herramienta desconocida, expresión inválida) se rechaza al cargarla, no a mitad de ejecución.

## Fuera de alcance (por ahora)

- Aprendizaje o ajuste automático de pesos/umbrales.
- Ejecución paralela de ramas.
- Interfaz gráfica para editar redes (el diagrama se mantiene a mano).
- Votación entre varias respuestas del LLM (se valorará después de tener caché y trazas).

## Requisitos funcionales

| ID | Requisito |
|----|-----------|
| RF-1 | El estado de una ejecución es un conjunto de **facts**: pares clave → valor tipado (número, texto, booleano, lista, nulo). |
| RF-2 | Una célula puede **percibir** (`sense`): ejecutar herramientas declaradas y guardar su resultado como facts. |
| RF-3 | Una célula puede **interpretar** (`llm`): pedir al LLM una salida con esquema, validarla y guardarla como facts. |
| RF-4 | Una célula puede **comprobar** (`checks`): reglas booleanas o heurísticas con pesos y umbral, evaluadas por el motor. |
| RF-5 | Una célula puede **derivar** (`writes`) facts nuevos a partir de expresiones. |
| RF-6 | Una célula emite una **conclusión** a partir de una plantilla sobre los facts, y opcionalmente un **resumen** después de que se disparen sus hijas. |
| RF-7 | Una célula se **dispara** hacia otras (`edges`) con condiciones; modo `all` (todas las que cumplan) o `first` (la primera que cumpla), en el orden declarado. |
| RF-8 | Las condiciones y plantillas usan un **lenguaje de expresiones seguro** (sin `eval` de Python). |
| RF-9 | Cada dominio puede **registrar herramientas propias** y solo puede usar herramientas registradas. |
| RF-10 | El resultado de una ejecución incluye: facts finales, conclusiones en orden de disparo y traza. |
| RF-11 | Una célula se dispara como máximo una vez por ejecución; hay límites de profundidad y de número de disparos. |

## Criterios de aceptación

- El escenario de auditoría de `config.py` (reglas `MAX_RETRIES == 3` y `TIMEOUT_SEC <= 15`) se ejecuta **sin LLM** y produce un informe con **las dos reglas**, idéntico en ejecuciones repetidas.
- Ninguna lógica de ese escenario queda escrita en el motor.
- Hay tests automáticos del evaluador de expresiones, del motor y de la célula LLM (con un cliente falso).
