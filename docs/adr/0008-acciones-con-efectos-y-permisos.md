# ADR 0008 — Acciones con efectos (`act`), permisos del dominio y ejecución de tests

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0002](../prd/0002-constructor-de-sistemas-con-llms-pequenos.md), [H004](../historias/H004-red-que-escribe-codigo-python.md)

## Contexto

Hasta ahora las herramientas solo leían (`sense`). Construir un proyecto exige crear carpetas, escribir ficheros y ejecutar tests. Esas acciones tienen efectos sobre la máquina del usuario y deben estar acotadas y ser explícitas.

## Decisión

### Sección `act`

Una célula puede declarar acciones que se ejecutan **después de decidir** (tras `sense`, `llm`, `checks` y `writes`). Tienen el mismo formato que `sense`, con condición opcional:

```json
"act": [
  { "tool": "replace_block", "args": { "file_path": "{fn.archivo}", "block": "{fn.nombre}", "content": "{implementar.codigo}", "expected_hash": "{stub.hash}" }, "as": "cambio", "when": "has('implementar.codigo')" }
]
```

`sense` también admite `when`.

### Efectos y permisos

- Cada herramienta declara su efecto al registrarse: ninguno (lectura), `write` o `exec`.
- `domain.json` declara `"permissions": {"write": true, "exec": true}`. Por defecto, todo es `false`.
- Al cargar el dominio se rechaza cualquier célula que use una herramienta cuyo efecto no esté permitido.
- Todas las rutas se resuelven dentro de `project_root`; cualquier ruta fuera de él es un error.
- `project_root` se puede sobrescribir desde la CLI (`--project-root`), para construir cada proyecto en su propio directorio.

### Ejecución de tests (`run_tests`, efecto `exec`)

- Subproceso `python` con un *runner* propio basado en `unittest`, que devuelve JSON.
- Directorio de trabajo: `project_root`. Límite de tiempo configurable (60 s por defecto).
- Entorno mínimo: solo `PATH`, `PYTHONPATH=project_root`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONHASHSEED=0` y `HOME`. No hereda otras variables (tokens, credenciales).
- Resultado estructurado: `ok`, `total`, `fallos`, y por cada fallo: `test`, `tipo` (`fail`/`error`), `mensaje`, `traza` (frames dentro del proyecto) y el **bloque afectado** (`archivo` + `bloque`), deducido del frame más profundo que no está en `tests/`. También `firma`: una cadena estable con los fallos, que sirve para detectar atascos.

### Errores como datos

Las herramientas con efectos devuelven `{ "ok": false, "error": "..." }` en vez de lanzar excepciones, para que la red pueda reaccionar (reintentar, revertir o informar). `ToolError` se reserva para errores de uso (argumentos inválidos, ruta fuera del proyecto).

## Alternativas consideradas

- **Contenedor Docker:** mejor aislamiento, pero añade un requisito de instalación y es más lento. Se podrá añadir como herramienta alternativa (`run_tests_docker`) sin cambiar la red.
- **No ejecutar código:** sin tests reales no hay criterio objetivo de terminado.
- **Permisos por célula en vez de por dominio:** más granular, pero el usuario decide sobre dominios, no sobre células.

## Consecuencias

- El código generado se ejecuta con los permisos del usuario. El límite de tiempo y el entorno mínimo reducen el riesgo, pero no son un aislamiento real; queda documentado en el README.
- La traza registra cada acción con efectos y su resultado.
