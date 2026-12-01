# H023 — Validar el código generado con herramientas estándar en lugar de parches

- **Estado:** Hecha
- **Fecha:** 2026-12-01
- **Nace de:** [H022](H022-parches-frente-a-soluciones.md)

## Dictado

> Validadores estándar

Con estas decisiones sobre la instalación:

> - Validador: **ruff**.
> - Dependencia: obligatoria, pero toda dependencia debe estar en un entorno virtual creado con virtualenv y generar su correspondiente requirements.txt

## Interpretación

Es el primer paso de la propuesta por capas de H022: sustituir los normalizadores a medida por validación con herramientas estándar, cuyos errores son precisos y valen para cualquier código Python ([ADR 0029](../adr/0029-validacion-con-herramientas-estandar.md)).

1. **Dependencias:** ruff se instala en el entorno virtual del proyecto (`env/`, creado con virtualenv). Las dependencias quedan fijadas en `requirements.txt` con versión exacta. Es obligatoria: si falta, las herramientas de edición fallan con un mensaje que indica cómo instalarla.
2. **Validación en cada edición de código** (`replace_block`, `insert_block`), antes de escribir:
   - `ruff check --fix` elimina de forma automática los imports no usados (regla F401);
   - se rechaza la edición si quedan errores de sintaxis (E9) o de pyflakes (F: nombres sin definir, redefiniciones, imports con `*`…) **en el bloque editado**, y el error de ruff se devuelve tal cual (`F821 Undefined name 'datos'`).
3. **Comprobación de importación** después de escribir: el módulo editado se importa en un subproceso con límite de tiempo. Si falla (import inexistente, import circular, error al cargar), se restaura el fichero y se devuelve el error de Python.
4. **Retirada de los parches que cubre el validador:**
   - `quitar_datos` → F821 (nombre sin definir);
   - normalización de nombres dentro del código → F821;
   - filtro de imports no usados → F401 con `--fix`;
   - `_import_valido` (`from math import round`) → comprobación de importación.
5. **Se mantienen**, porque no son parches de salida sino reglas del diseño o normalizaciones del plan, donde no hay herramienta estándar: los imports de funciones del plan dentro de la función, que evitan ciclos por construcción, y las normalizaciones de identificadores, firmas, duplicados y límites del plan.

**Suposición:** los proyectos generados siguen usando solo la biblioteca estándar. Si en el futuro necesitan dependencias, cada proyecto tendrá su propio entorno virtual y su `requirements.txt`, con el mismo criterio.

## Historias de usuario

### H023.1 — Dependencias en un entorno virtual

Como **usuario**, quiero que toda dependencia esté en un entorno virtual con su `requirements.txt`, para reproducir la instalación.

- [x] ruff instalado en `env/` y `requirements.txt` con la versión exacta.
- [x] README: instalación con virtualenv y `pip install -r requirements.txt`.

### H023.2 — Validación estándar del código editado

Como **usuario**, quiero que el código generado se valide con ruff y comprobando que se importa, para recibir errores precisos y genéricos en lugar de depender de parches a medida.

- [x] `replace_block` e `insert_block` validan con ruff (corrigiendo F401) y rechazan errores E9/F en el bloque editado.
- [x] Después de escribir, se comprueba que el módulo se importa; si no, se restaura el fichero.
- [x] Si ruff no está instalado, error claro con la instrucción de instalación.

### H023.3 — Menos parches

- [x] Se retiran `quitar_datos`, la normalización de nombres en el código, el filtro de imports no usados y `_import_valido`.

### H023.4 — Medición

- [x] Peldaños 1–4 medidos de nuevo (3 repeticiones), comparando con los resultados con parches.

#### Resultado (2026-12-01, `qwen2.5:3b` + `qwen2.5-coder:3b`, 3 repeticiones por peldaño)

| Peldaño | Con parches | Con validadores estándar |
|---|---|---|
| 1. Una función | 100 % | **100 %** (11 s) |
| 2. Dos funciones independientes | 100 % | **100 %** (19 s) |
| 3. Una función usa a otra | 100 % | **100 %** (21 s) |
| 4. Tres funciones en dos módulos | 77,8 % | **77,8 %** (91 s) |

- **Retirar los parches no ha costado nada:** los mismos resultados con menos código a medida, y los errores que recibe el LLM son los de ruff y los de Python.
- Los dos fallos que quedan en el peldaño 4 son iguales en las 3 repeticiones y pertenecen a la clase «dos fuentes de verdad» de H022. Los tests cambian los argumentos de un ejemplo pero mantienen su resultado: `calcular_total_del_pedido` con otra lista espera 48.4, y `precio_con_iva` con otro precio espera 12.71. **La implementación es correcta y el test, no.**
- Por la regla de no parchear, no se corrige de forma puntual. La solución de fondo pendiente: los ejemplos del **contexto del usuario** (que aquí son correctos y explícitos) deberían ser la fuente de verdad de los tests, en lugar de que el LLM los reescriba.

## Trazabilidad

- [ADR 0029](../adr/0029-validacion-con-herramientas-estandar.md), [H022](H022-parches-frente-a-soluciones.md).
