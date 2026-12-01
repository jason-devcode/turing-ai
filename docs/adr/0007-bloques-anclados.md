# ADR 0007 — Bloques anclados para leer y editar ficheros

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0002](../prd/0002-constructor-de-sistemas-con-llms-pequenos.md), [H005](../historias/H005-contexto-retroalimentado-y-bloques-anclados.md)

## Contexto

Un LLM pequeño no puede leer ni reescribir ficheros enteros. Los números de línea no sirven como referencia porque cambian con cada edición. Hace falta una forma de leer solo un trozo de un fichero, volver a encontrarlo después aunque se haya movido o cambiado, y editarlo con garantías.

## Decisión

### Bloque

Un fichero se divide en **bloques**. Cada bloque tiene:

| Campo | Ejemplo | Uso |
|---|---|---|
| `path` | `calcular_total`, `Carrito.agregar`, `Requisitos/Reglas`, `p#3` | Identidad principal, estable mientras no se renombre |
| `kind` | `function`, `method`, `class`, `assign`, `imports`, `docstring`, `main`, `stmt`, `section`, `code`, `paragraph` | Tipo de bloque |
| `signature` | `def calcular_total(items: list) -> float` | Identidad secundaria (cabecera) |
| `hash` | `3fa1c9e0b2d4` | Huella del contenido normalizado (sha256, 12 caracteres) |
| `lines` | `12-30` | **Solo informativo**; nunca se usa para localizar |

División por tipo de fichero:

- **Python** (`ast`): docstring del módulo, grupos de imports, funciones, clases, métodos (`Clase.metodo`), asignaciones de nivel superior, `if __name__ == "__main__"` y otras sentencias (`stmt#n`). Los decoradores forman parte de su bloque.
- **Markdown:** secciones por encabezado, con ruta jerárquica (`Titulo/Subtitulo`), y bloques de código de cada sección (`Titulo/code#1`). Se ignoran los encabezados dentro de bloques de código.
- **Texto:** párrafos separados por líneas en blanco (`p#1`, `p#2`…).

Las rutas son únicas dentro de un fichero; si se repiten, se añade `#2`, `#3`…

### Localización

Una referencia puede ser una ruta (`"Carrito.agregar"`) o un objeto con `path`, `hash` y `signature`. Se busca en este orden y se informa del método usado (`matched_by`):

1. `path` exacto.
2. `hash` igual (el bloque se movió o se renombró sin cambiar su contenido).
3. `signature` igual.
4. Último segmento de la ruta igual y único (por ejemplo, un método que cambió de clase).
5. Similitud de ruta (`difflib`, umbral 0,8).

### Edición

- `replace_block(file, block, content, expected_hash)`: vuelve a localizar el bloque. Si se pasa `expected_hash` y el bloque actual tiene otro hash, **no escribe** y devuelve un conflicto. Reindenta el contenido nuevo al nivel del bloque original (el LLM puede escribir un método sin sangría).
- `insert_block(file, content, parent|after)`: inserta como último hijo de una clase o sección (sustituyendo un cuerpo que solo contenga `pass`), después de un bloque, o al final del fichero.
- `ensure_imports(file, imports)`: añade solo los imports que falten, en el bloque de imports.
- En ficheros Python, una edición cuyo resultado no compila **no se escribe**; se devuelve el error con su línea.
- Las escrituras son atómicas (fichero temporal y `rename`).
- Todas devuelven un resultado estructurado: `ok`, `error`, `matched_by`, `old_hash`, `new_hash` y `previous_content` (para poder revertir).

## Alternativas consideradas

- **Números de línea con margen de búsqueda:** frágiles en cuanto hay varias ediciones.
- **Diffs o parches generados por el LLM:** los modelos pequeños generan parches mal formados con frecuencia.
- **Reescribir ficheros completos:** obliga a tener el fichero entero en el contexto, que es justo lo que se quiere evitar.
- **Árbol sintáctico concreto (`libcst`):** conserva mejor el formato, pero añade una dependencia; `ast` más trabajo por líneas basta para bloques completos.

## Consecuencias

- El LLM trabaja con unidades pequeñas y nombradas, y se le puede dar un índice compacto del fichero (`outline`) en vez del contenido completo.
- Los comentarios sueltos entre bloques de Python no pertenecen a ningún bloque y se conservan tal cual.
- Una edición puede rechazarse por conflicto; la red debe volver a leer el bloque y reintentar.
