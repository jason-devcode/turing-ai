# ADRs (Architecture Decision Records)

Cada ADR registra **una** decisión de arquitectura: el contexto, la decisión tomada, las alternativas descartadas y sus consecuencias.

## Convenciones

- Un fichero por decisión: `NNNN-titulo-en-kebab-case.md`, numeración correlativa. Plantilla: [`template.md`](template.md).
- Estados: `Propuesto` → `Aceptado` → (`Obsoleto` | `Sustituido por NNNN`).
- Un ADR aceptado no se edita salvo para cambiar su estado: si la decisión cambia, se escribe un ADR nuevo que lo sustituya.

## Índice

| Nº | Decisión | Estado |
|----|----------|--------|
| [0001](0001-registrar-decisiones-de-arquitectura.md) | Registrar decisiones de arquitectura con ADRs | Aceptado |
| [0002](0002-el-llm-propone-el-motor-decide.md) | El LLM propone, el motor decide | Aceptado |
| [0003](0003-estado-como-pizarra-de-facts.md) | Estado como pizarra de facts | Aceptado |
| [0004](0004-celulas-declarativas-y-dominios.md) | Células declarativas y dominios como paquetes | Aceptado |
| [0005](0005-llm-con-salida-por-esquema-y-cache.md) | LLM con salida por esquema, validación y caché | Aceptado |
| [0006](0006-iteracion-loop-y-foreach.md) | Iteración: `loop` y `foreach` con ámbitos y detección de atasco | Aceptado |
| [0007](0007-bloques-anclados.md) | Bloques anclados para leer y editar ficheros | Aceptado |
| [0008](0008-acciones-con-efectos-y-permisos.md) | Acciones con efectos, permisos del dominio y ejecución de tests | Aceptado |
| [0009](0009-contexto-minimo-y-retroalimentado.md) | Contexto mínimo y retroalimentado para el LLM | Aceptado |
| [0010](0010-construccion-guiada-por-tests.md) | Construcción guiada por tests | Aceptado |
| [0011](0011-generacion-de-redes-de-celulas.md) | Generación de redes de células por el propio sistema | Aceptado |
| [0012](0012-retroalimentacion-del-ciclo-de-correccion.md) | Retroalimentación del ciclo de corrección (línea exacta, sin efecto, rotación) | Aceptado |
| [0013](0013-modelos-por-rol.md) | Modelos por rol (general para lenguaje, de código para código) | Aceptado |
| [0014](0014-normalizacion-determinista-antes-que-reintento.md) | Normalización determinista antes que reintento | Aceptado |
| [0015](0015-acotar-salidas-y-priorizar-correcciones.md) | Acotar salidas de modelos pequeños y priorizar correcciones por impacto | Aceptado |
| [0016](0016-atasco-por-grupos-sin-intentar.md) | El progreso de un bucle con rotación incluye lo que queda por intentar | Aceptado |
| [0017](0017-contrato-de-retorno-en-el-plan.md) | Contrato de retorno explícito en el plan (qué devuelve y en qué unidades) | Aceptado |
| [0018](0018-catalogo-de-funciones-e-imports-automaticos.md) | Catálogo de funciones del sistema e imports automáticos | Aceptado |
| [0019](0019-tests-desde-los-ejemplos-del-plan.md) | Tests generados desde los ejemplos del plan: una sola fuente de verdad | Sustituido por 0023 |
| [0020](0020-ejemplos-como-formulas.md) | Resultados de los ejemplos como fórmulas: el LLM formula, el motor calcula | Aceptado |
| [0021](0021-ejemplos-por-funcion.md) | Ejemplos en una célula propia por función | Sustituido por 0023 |
| [0022](0022-exigir-formulas.md) | Las fórmulas en resultados decimales son obligatorias | Sustituido por 0023 |
| [0023](0023-volver-a-tests-del-llm.md) | Volver a los tests escritos por el LLM como estrategia por defecto | Aceptado |
| [0024](0024-medicion-con-plan-fijo.md) | Medición de estrategias con plan fijo, estrategia por fact y semillas por repetición | Aceptado |
| [0025](0025-revision-del-plan.md) | Revisión semántica del plan, función a función, que aconseja pero no bloquea | Aceptado |
| [0026](0026-revision-desactivada-por-defecto.md) | Revisión del plan desactivada por defecto | Aceptado |
| [0027](0027-reimplementar-desde-cero.md) | Reimplementar desde cero cuando las correcciones de la implementación no tienen efecto | Aceptado |
| [0028](0028-formula-en-el-plan.md) | Fórmula en código en el plan cuando una función usa otras | Aceptado |
| [0029](0029-validacion-con-herramientas-estandar.md) | Validación del código con herramientas estándar (ruff + importación) en lugar de normalizadores a medida | Aceptado |
| [0030](0030-nucleo-puro-y-bordes-de-entrada-salida.md) | Núcleo puro y bordes de entrada y salida en el plan | Aceptado |
| [0031](0031-codigo-fuera-del-json.md) | El código del LLM viaja como texto, no dentro de JSON | Aceptado |
| [0032](0032-formulas-verificadas-contra-ejemplos.md) | Las fórmulas del plan se verifican contra sus ejemplos (los ejemplos mandan) | Aceptado |
| [0033](0033-escenarios-del-usuario-como-aceptacion.md) | Los escenarios de uso del contexto son tests de aceptación protegidos | Aceptado |
| [0034](0034-arquetipo-cli.md) | Arquetipo de aplicación CLI: la interfaz la fija el motor | Aceptado |
| [0035](0035-correcciones-como-ediciones.md) | Las correcciones son ediciones BUSCAR/REEMPLAZAR, y el objetivo lo decide el motor cuando lo sabe | Aceptado |
| [0036](0036-cli-con-despachador-y-una-funcion-por-orden.md) | En una CLI, el motor genera el despachador y el modelo implementa una función por orden | Aceptado |
| [0037](0037-politica-de-iteracion.md) | Política de iteración: primero lo protegido, presupuesto por test y cuarentena | Aceptado |
| [0038](0038-candidatos-y-exploracion.md) | Varios candidatos elegidos por los tests, y exploración en los reintentos | Aceptado |
| [0039](0039-funciones-pequenas-y-modelos-cargados.md) | Funciones pequeñas y modelos cargados en memoria | Aceptado |
| [0040](0040-seccion-del-contexto-por-funcion.md) | Cada función recibe la parte del contexto del usuario que la describe | Aceptado |
| [0041](0041-el-motor-decide-por-el-contenido.md) | El motor decide por el contenido, no por las etiquetas, y extrae lo que corresponde | Aceptado |
| [0042](0042-catalogo-de-componentes-web.md) | La web se escribe con un catálogo de componentes Material 3 (Tailwind) y reglas de UX comprobadas | Propuesto |
| [0043](0043-qwen3-8b-modelo-unico.md) | Qwen3 8B (IQ4_XS) como modelo único para los dos roles | Aceptado |
