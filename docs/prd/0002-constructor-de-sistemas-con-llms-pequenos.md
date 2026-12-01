# PRD 0002 — Constructor de sistemas con LLMs pequeños

- **Estado:** Aprobado
- **Fecha:** 2026-12-01
- **Depende de:** [PRD 0001](0001-red-de-celulas-deterministas.md)
- **Historias:** [H004](../historias/H004-red-que-escribe-codigo-python.md), [H005](../historias/H005-contexto-retroalimentado-y-bloques-anclados.md)
- **ADRs relacionados:** [0006](../adr/0006-iteracion-loop-y-foreach.md), [0007](../adr/0007-bloques-anclados.md), [0008](../adr/0008-acciones-con-efectos-y-permisos.md), [0009](../adr/0009-contexto-minimo-y-retroalimentado.md), [0010](../adr/0010-construccion-guiada-por-tests.md), [0011](../adr/0011-generacion-de-redes-de-celulas.md)

## Problema

Los LLMs locales pequeños (por ejemplo `qwen2.5-coder:7b`) manejan poco contexto. Cuando se les pide construir un sistema completo:

- pierden el hilo en cuanto el código no cabe entero en la ventana de contexto;
- para modificar código necesitan reescribir ficheros enteros o dependen de números de línea, que cambian con cada edición;
- se atascan repitiendo el mismo intento fallido sin darse cuenta;
- no tienen un criterio objetivo de cuándo han terminado ni de si una modificación ha roto algo que ya funcionaba.

## Visión

BrainContext es una **red de reglas y contextos** que guía al LLM pequeño. El contexto no es un historial que crece, sino que se **retroalimenta a través de las células**: sus reglas, sus relaciones con otras células, los ficheros que leen y los resultados de las vueltas anteriores. Cada llamada al LLM recibe solo lo necesario para un paso pequeño y verificable.

Con esa red, el sistema puede:

1. Recibir un **contexto** (requisitos en texto o Markdown).
2. **Planificar** un sistema en módulos y funciones pequeñas, en ficheros granulares.
3. **Crear** la estructura del proyecto (carpetas, paquetes, ficheros).
4. Escribir los **tests antes** que la implementación.
5. **Implementar** función a función, leyendo y modificando solo el bloque de código necesario.
6. **Iterar** ejecutando los tests y corrigiendo el bloque que falla, sin romper lo que ya funcionaba y sin quedarse atascado.
7. **Crear la red de células de negocio** del sistema construido, para que ese sistema tenga sus propias reglas ejecutables con BrainContext.

## Objetivos

1. **Lectura y edición por bloques anclados:** el sistema localiza bloques (funciones, métodos, clases, secciones de Markdown, bloques de código, párrafos) por su identidad, no por número de línea, y solo edita un bloque si sigue siendo el que se leyó.
2. **Iteración acotada:** la red puede repetir sub-redes (bucles) y recorrer listas, siempre con límites y con detección de atasco.
3. **Contexto mínimo:** cada llamada al LLM recibe solo los facts que su célula declara, las reglas con las que se validará su salida y el error de la vuelta anterior.
4. **Criterio objetivo de terminado:** los tests del proyecto generado. Una corrección que rompe tests que pasaban se revierte.
5. **Seguridad:** las escrituras y la ejecución de código solo ocurren dentro del directorio del proyecto y si el dominio lo declara en sus permisos.
6. **Redes que crean redes:** el sistema genera dominios de BrainContext válidos para el sistema construido. El LLM escribe solo las partes mínimas (condiciones y textos); el motor ensambla y valida el JSON.

## Fuera de alcance (por ahora)

- Proyectos en lenguajes distintos de Python (la lectura por bloques sí admite Markdown y texto).
- Dependencias externas en los proyectos generados (solo biblioteca estándar; tests con `unittest`).
- Aislamiento fuerte de la ejecución (contenedores). La ejecución es en un subproceso local con límite de tiempo y entorno mínimo.
- Modificar proyectos existentes grandes que no sigan la estructura generada (se abordará en otro PRD).

## Requisitos funcionales

| ID | Requisito |
|----|-----------|
| RF-1 | El motor ofrece `loop` (repetir una sub-red hasta una condición, con máximo de vueltas) y `foreach` (ejecutar una sub-red por elemento de una lista). |
| RF-2 | Un `loop` detecta el atasco: si el valor de progreso no cambia durante `patience` vueltas, se detiene y lo deja en un fact. |
| RF-3 | Una célula puede ejecutar acciones con efectos (`act`) después de decidir, con condición opcional por acción. |
| RF-4 | Las herramientas declaran su efecto (`write`, `exec`); un dominio solo puede usarlas si sus `permissions` lo permiten, comprobado al cargar. |
| RF-5 | Los ficheros se leen como bloques con ruta, tipo, firma, hash y líneas (las líneas son solo informativas). |
| RF-6 | Un bloque se localiza por ruta; si no está, por hash, por firma, por nombre y por similitud, informando de qué método lo encontró. |
| RF-7 | Una edición de bloque recibe el hash esperado; si el bloque actual no coincide, la edición se rechaza como conflicto. |
| RF-8 | Una edición que deja un fichero Python con errores de sintaxis no se escribe. |
| RF-9 | Las herramientas de edición y de tests devuelven resultados estructurados (`ok`, `error`, …) en lugar de fallar, para que la red pueda decidir. |
| RF-10 | La ejecución de tests devuelve los fallos estructurados (test, mensaje, fichero, línea y bloque afectado) y una firma para detectar atascos. |
| RF-11 | Los resultados con forma de objeto se aplanan en facts (`pruebas.ok`, `pruebas.total`). |
| RF-12 | La sección `llm` admite entradas por prefijo (`fn.*`) y una lista de `rules` que se muestran al LLM. |
| RF-13 | El dominio `dev_python` implementa el flujo completo: plan → estructura → tests → implementación → corrección → red de negocio. |
| RF-14 | La red de negocio generada se valida con `load_domain` y se ejecuta con los valores de ejemplo de sus facts. |

## Criterios de aceptación

- Con un contexto de ejemplo (`domains/dev_python/ejemplos/`), `qwen2.5-coder:7b` construye un proyecto en `workspace/` cuyos tests se ejecutan, y la red informa de cuántos pasan.
- Si queda algún test en rojo, la red termina igualmente: por máximo de vueltas o por atasco, con un informe de los fallos restantes. Nunca se queda en un bucle infinito.
- El proyecto generado incluye una red de células de negocio válida (`brain/`) que se ejecuta con `python -m braincontext`.
- Hay tests automáticos (sin LLM) de bloques anclados, iteración, permisos, herramientas de código y del flujo de `dev_python` con un cliente LLM falso.
