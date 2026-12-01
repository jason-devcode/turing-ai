# ADR 0029 — Validación del código con herramientas estándar (ruff + importación) en lugar de normalizadores a medida

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H023](../historias/H023-validadores-estandar.md), [H022](../historias/H022-parches-frente-a-soluciones.md). Restringe el [ADR 0014](0014-normalizacion-determinista-antes-que-reintento.md) a las normalizaciones del plan; sustituye las normalizaciones del código generado.

## Contexto

Entre H012 y H021 se añadieron normalizadores a medida para defectos concretos del código que escribía el LLM: `datos.fn.X`, nombres con tilde, imports no usados, `from math import round`, imports circulares… Cada peldaño traía defectos nuevos. La mayoría pertenecen a clases de errores que las herramientas estándar de Python detectan de forma general: nombres sin definir, imports no usados o imposibles, y módulos que no se pueden importar.

## Decisión

1. **ruff obligatorio**, instalado en el entorno virtual del proyecto (virtualenv) y fijado en `requirements.txt`. El motor genérico (`braincontext`) sigue sin dependencias propias; las herramientas de edición de código sí exigen ruff.
2. **Validación antes de escribir**, en `replace_block` e `insert_block` de ficheros Python:
   - `ruff check --fix --select F401 --stdin-filename <fichero>` elimina los imports no usados;
   - `ruff check --select E9,F --ignore F841,F541` sobre el fichero resultante. Los errores **dentro del bloque editado** rechazan la edición y se devuelven con su código y su mensaje de ruff (`F821 Undefined name 'datos'`). Los errores en otras partes del fichero no se atribuyen a esta edición.
3. **Comprobación de importación después de escribir:** el módulo editado (`paquete.modulo` o `tests.test_x`) se importa en un subproceso aislado, con `PYTHONPATH` en la raíz del proyecto y un límite de tiempo. Si falla, se restaura el contenido anterior y se devuelve la última línea del error de Python (por ejemplo, `ImportError: cannot import name 'round' from 'math'` o un import circular).
4. **Se retiran los normalizadores de código** que esto cubre: `quitar_datos`, `normalizar_nombres` (en código), el filtro de imports no usados de `_preparar_imports` y `_import_valido`.
5. **Se mantienen:**
   - las reglas de diseño que evitan errores por construcción (los imports de funciones del plan van dentro de la función);
   - las normalizaciones **del plan** (identificadores, firmas, duplicados, límites y fórmulas), que no tienen herramienta estándar equivalente;
   - la validación estructural propia de cada herramienta (por ejemplo, que la función mantenga su nombre y sus parámetros).

## Alternativas consideradas

- **Seguir con normalizadores a medida:** no escala; cada modelo y cada peldaño traen defectos nuevos.
- **mypy además de ruff:** queda para más adelante; con modelos pequeños puede generar muchos avisos de tipos.
- **Validar solo al ejecutar los tests:** los errores llegan mezclados con los de lógica y el ciclo de corrección los trata como fallos de test.

## Consecuencias

- Los errores que recibe el LLM son los de herramientas estándar: precisos y válidos para cualquier código.
- Algunos defectos que antes se arreglaban solos (por ejemplo, `datos.fn.X`) ahora cuestan un reintento con el error de ruff. Se mide si compensa.
- Cada edición tarda un poco más (ruff tarda milisegundos; la importación, un subproceso).
