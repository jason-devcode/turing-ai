# Historias (requisitos dictados)

Cada documento recoge un requisito **tal como se dictó** y **cómo se interpretó**, expresado como historias de usuario con criterios de aceptación. Es la fuente de la que salen los [PRDs](../prd/README.md) y los [ADRs](../adr/README.md).

## Formato de cada documento

1. **Dictado:** el texto literal del requisito, sin corregir.
2. **Interpretación:** qué se entiende que se pide, qué problema hay detrás y qué decisiones implica. Si algo es ambiguo, se indica la suposición tomada.
3. **Historias de usuario:** `Como <rol>, quiero <capacidad>, para <beneficio>`, cada una con sus criterios de aceptación verificables.
4. **Trazabilidad:** PRDs, ADRs y código donde se implementa.
5. **Estado:** `Pendiente` → `En curso` → `Hecha` (o `Descartada`).

## Convenciones

- Un fichero por dictado: `HNNN-titulo-en-kebab-case.md`, numerado por orden de llegada.
- El dictado no se edita nunca. Si un dictado posterior cambia o aclara uno anterior, se crea una historia nueva y se enlazan.
- Las historias se identifican como `HNNN.n` (por ejemplo `H004.2`).

## Índice

| Nº | Título | Estado |
|----|--------|--------|
| [H001](H001-no-determinismo-de-las-reglas.md) | Una regla desaparece del resultado final | Hecha |
| [H002](H002-red-de-celulas-determinista.md) | Red de células determinista, como neuronas | Hecha |
| [H003](H003-documentar-e-implementar-el-diseno.md) | Documentar el diseño (README, PRDs, ADRs) e implementarlo | Hecha |
| [H004](H004-red-que-escribe-codigo-python.md) | Red que escribe código Python y crea proyectos | En curso |
| [H005](H005-contexto-retroalimentado-y-bloques-anclados.md) | Contexto retroalimentado para LLMs pequeños y bloques anclados | En curso |
| [H006](H006-documentacion-antes-que-codigo.md) | Documentación antes que código | Hecha |
| [H007](H007-registrar-requisitos-como-historias.md) | Registrar los requisitos dictados como historias | Hecha |
| [H008](H008-comparar-modelos.md) | Comparar resultados con un modelo más pequeño y rápido | En curso |
| [H009](H009-combinar-modelos-por-tarea.md) | Combinar modelos: general para el lenguaje, de código para implementar | Hecha |
| [H010](H010-acotar-salidas-y-priorizar-correcciones.md) | Acotar las salidas del modelo de código y priorizar las correcciones | Hecha |
| [H011](H011-atasco-por-grupos-y-decimales.md) | Detección de atasco por grupos y comparación de decimales | Hecha |
| [H012](H012-datos-en-codigo-y-contrato-de-retorno.md) | Quitar `datos` del código y explicitar qué devuelve cada función | Hecha |
| [H013](H013-catalogo-de-funciones-entre-modulos.md) | Catálogo de funciones del sistema e imports entre módulos | Hecha |
| [H014](H014-tests-desde-los-ejemplos-del-plan.md) | Tests generados desde los ejemplos del plan, sin LLM | Hecha |
| [H015](H015-ejemplos-como-formulas.md) | Resultados de los ejemplos del plan como fórmulas calculadas por el motor | Hecha |
| [H016](H016-exigir-formulas.md) | Exigir fórmulas en los resultados numéricos de los ejemplos | Hecha |
| [H017](H017-volver-a-tests-del-llm.md) | Volver a los tests escritos por el LLM (estrategia de H012) | Hecha |
| [H018](H018-nombres-normalizados-en-el-codigo.md) | Los nombres de funciones en el código siguen la normalización del plan | Hecha |
| [H019](H019-medicion-con-plan-fijo.md) | Medir las estrategias con el plan fijo y varias repeticiones | Hecha |
| [H020](H020-revisar-el-plan.md) | Revisar el plan contra el contexto antes de construir | Hecha |
| [H021](H021-empezar-por-una-funcion.md) | Empezar por un sistema de una sola función e ir mejorando poco a poco | En curso |
| [H022](H022-parches-frente-a-soluciones.md) | Más parches que soluciones: revisar el enfoque | En curso |
| [H023](H023-validadores-estandar.md) | Validar el código generado con herramientas estándar en lugar de parches | Hecha |
| [H024](H024-modelos-de-4b.md) | Probar modelos de 4B | Hecha |
| [H025](H025-peldanos-de-aplicacion.md) | Peldaños con forma de aplicación y lista de modelos para probarlos después | En curso |
| [H026](H026-diagnostico-peldano-8.md) | Diagnóstico real de por qué falla el peldaño 8 | En curso |
| [H027](H027-modelos-mas-pequenos.md) | Probar modelos más pequeños con la red mejorada | En curso |
| [H028](H028-web-con-catalogo-de-componentes.md) | Web con un catálogo de componentes Material 3 y reglas de experiencia de usuario | Propuesta |
