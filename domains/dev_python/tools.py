"""Herramientas del dominio dev_python (ADR 0010, 0011).

Validan y normalizan lo que propone el LLM ANTES de tocar ficheros, y devuelven errores
como datos para que el bucle correspondiente se los pase al LLM en el siguiente intento.
"""

from __future__ import annotations

import ast
import json
import keyword
import re
import sys
import textwrap
import unicodedata
from typing import Any

from braincontext.blocks import find_block, parse_blocks, strip_code_fences
from braincontext.codetools import ensure_imports, insert_block, read_block, replace_block, write_file
from braincontext.expr import ExprError, compile_expr, evaluate, referenced_facts
from braincontext.tools import ToolContext, ToolError, ToolRegistry

MAX_MODULOS = 4
MAX_FUNCIONES = 5
MAX_REGLAS = 6
MAX_TESTS_POR_FUNCION = 3
_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")
_UNIDADES = re.compile(
    r"(euro|€|porcentaje|%|fracci|proporci|entre 0 y 1|entre 0 y 100|unidad|cantidad|d[ií]as?\b|hora|minuto|segundo|"
    r"n[uú]mero de|veces|puntos|metros|kil|gramo|litro|bytes?|precio|importe|total de)",
    re.I,
)
_NUMERICOS = {"int", "float", "Decimal", "decimal.Decimal", "complex"}
_FACT_KEY = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)+$")


def normalize_ident(name: Any) -> str | None:
    """Normalización determinista a snake_case ASCII (ADR 0014): 'Línea Pedido' -> 'linea_pedido'."""
    if not isinstance(name, str):
        return None
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    ascii_name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", ascii_name).lower()  # camelCase -> camel_case
    ascii_name = re.sub(r"[^a-z0-9_]+", "_", ascii_name)
    ascii_name = re.sub(r"_+", "_", ascii_name).strip("_")
    if not ascii_name:
        return None
    return "_" + ascii_name if ascii_name[0].isdigit() else ascii_name


def _ident(name: Any, what: str, errores: list[str], normalizaciones: list[str]) -> str | None:
    """Normaliza un identificador; devuelve None (y añade un error concreto) si no se puede usar."""
    fixed = normalize_ident(name)
    if fixed is None:
        errores.append(f"{what}: falta un nombre válido (recibido {name!r}); usa snake_case, por ejemplo 'calcular_total'")
        return None
    if keyword.iskeyword(fixed):
        errores.append(f"{what} '{fixed}' es una palabra reservada de Python; usa por ejemplo '{fixed}_valor'")
        return None
    if fixed != name:
        normalizaciones.append(f"{what}: '{name}' → '{fixed}'")
    return fixed


def _camel(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_"))


def _parse_signature(firma: str) -> tuple[ast.FunctionDef | None, str | None]:
    text = firma.strip()
    text = re.sub(r"^(async\s+)?def\s+", "", text).rstrip(":").strip()
    try:
        tree = ast.parse(f"def {text}:\n    pass\n")
    except SyntaxError as exc:
        return None, f"firma inválida '{firma}': {exc.msg}"
    node = tree.body[0]
    assert isinstance(node, ast.FunctionDef)
    return node, None


def _arg_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    a = node.args
    return [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs] + ([a.vararg.arg] if a.vararg else []) + ([a.kwarg.arg] if a.kwarg else [])


# --- Plan --------------------------------------------------------------------------


def validar_plan(ctx: ToolContext, paquete: Any, modulos: Any, reglas: Any = None, descripcion: Any = "") -> dict[str, Any]:
    """Valida el plan del LLM. Normaliza lo mecánico (ADR 0014) y devuelve errores concretos del resto."""
    errores: list[str] = []
    normalizaciones: list[str] = []
    paquete = _ident(paquete, "paquete", errores, normalizaciones)
    if paquete is not None and (paquete in sys.stdlib_module_names or paquete in {"tests", "test", "brain"}):
        errores.append(f"paquete '{paquete}' choca con un módulo de la biblioteca estándar o reservado; usa por ejemplo '{paquete}_app'")
    if not isinstance(modulos, list) or not modulos:
        errores.append("modulos debe ser una lista con al menos un módulo")
        modulos = []
    if len(modulos) > MAX_MODULOS:
        errores.append(f"como máximo {MAX_MODULOS} módulos (hay {len(modulos)}); agrupa funciones relacionadas")

    funciones: list[dict[str, Any]] = []
    vistos_mod: set[str] = set()
    vistos_fn: set[str] = set()
    for i, mod in enumerate(modulos):
        if not isinstance(mod, dict):
            errores.append(f"modulos[{i}] debe ser un objeto")
            continue
        nombre_mod = _ident(mod.get("nombre"), f"modulos[{i}].nombre", errores, normalizaciones)
        if nombre_mod is None:
            continue
        if nombre_mod in vistos_mod or nombre_mod == "__init__":
            errores.append(f"módulo duplicado o reservado: '{nombre_mod}'; usa otro nombre")
            continue
        vistos_mod.add(nombre_mod)
        fns = mod.get("funciones")
        if not isinstance(fns, list) or not fns:
            errores.append(f"el módulo {nombre_mod} necesita al menos una función")
            continue
        if len(fns) > MAX_FUNCIONES:
            errores.append(f"el módulo {nombre_mod} tiene {len(fns)} funciones; máximo {MAX_FUNCIONES}, divídelo en dos módulos")
        for j, fn in enumerate(fns):
            where = f"{nombre_mod}.funciones[{j}]"
            if not isinstance(fn, dict):
                errores.append(f"{where} debe ser un objeto")
                continue
            original = fn.get("nombre")
            nombre = _ident(original, f"{where}.nombre", errores, normalizaciones)
            if nombre is None:
                continue
            if nombre in vistos_fn:
                errores.append(f"función duplicada en el plan: '{nombre}'; los nombres deben ser únicos en todo el sistema (por ejemplo '{nombre}_{nombre_mod}')")
                continue
            vistos_fn.add(nombre)
            node, err = _parse_signature(str(fn.get("firma", "")))
            if err:
                errores.append(f"{where}: {err}; usa el formato {nombre}(parametro: tipo) -> tipo")
                continue
            if node.name != nombre and normalize_ident(node.name) in (nombre, normalize_ident(original)):
                normalizaciones.append(f"{where}.firma: '{node.name}' → '{nombre}'")
                node.name = nombre  # la firma se ajusta al nombre normalizado
            if node.name != nombre:
                errores.append(f"{where}: la firma define '{node.name}' pero la función se llama '{nombre}'; usa la firma {nombre}(...)")
                continue
            devuelve = str(fn.get("devuelve") or "").strip()  # ADR 0017: contrato de retorno
            retorno = ast.unparse(node.returns) if node.returns is not None else ""
            if len(devuelve) < 10:
                errores.append(f"{where} ({nombre}): falta 'devuelve', qué devuelve y en qué unidades; por ejemplo 'importe del descuento en euros' o 'True si la línea es válida'")
                continue
            if retorno in _NUMERICOS and not _UNIDADES.search(devuelve):
                errores.append(f"{where} ({nombre}): devuelve {retorno} pero 'devuelve' no indica la unidad o escala ('{devuelve}'); por ejemplo 'importe en euros', 'porcentaje entre 0 y 100' o 'fracción entre 0 y 1'")
                continue
            firma = ast.unparse(node).split("\n")[0].removeprefix("def ").rstrip(":")
            funciones.append({
                "modulo": nombre_mod,
                "nombre": nombre,
                "firma": firma,
                "descripcion": str(fn.get("descripcion", "")),
                "devuelve": devuelve,
                "ejemplos": [str(x) for x in fn.get("ejemplos", []) if isinstance(x, (str, int, float))],
                "archivo": f"{paquete}/{nombre_mod}.py",
                "test_archivo": f"tests/test_{nombre_mod}.py",
                "test_clase": f"Test{_camel(nombre_mod)}",
            })

    reglas_ok: list[dict[str, str]] = []
    if reglas is None:
        reglas = []
    if not isinstance(reglas, list):
        errores.append("reglas_negocio debe ser una lista")
        reglas = []
    if len(reglas) > MAX_REGLAS:
        errores.append(f"como máximo {MAX_REGLAS} reglas de negocio; quédate con las más importantes")
    vistas_r: set[str] = set()
    for i, r in enumerate(reglas[:MAX_REGLAS]):
        if not isinstance(r, dict):
            errores.append(f"reglas_negocio[{i}] debe ser un objeto")
            continue
        rid = _ident(r.get("id"), f"reglas_negocio[{i}].id", errores, normalizaciones)
        if rid is None:
            continue
        if rid in vistas_r or rid in vistos_fn:
            errores.append(f"id de regla duplicado o igual a una función: '{rid}'; usa por ejemplo 'regla_{rid}'")
            continue
        vistas_r.add(rid)
        reglas_ok.append({"id": rid, "descripcion": str(r.get("descripcion", ""))})

    ok = not errores
    return {
        "ok": ok,
        "errores": errores,
        "normalizaciones": normalizaciones,
        "paquete": paquete if ok else None,
        "descripcion": str(descripcion or ""),
        "modulos": sorted(vistos_mod) if ok else [],
        "funciones": funciones if ok else [],
        "reglas": reglas_ok if ok else [],
    }


# --- Estructura ----------------------------------------------------------------------


def _stub(fn: dict[str, Any]) -> str:
    doc = fn["descripcion"].strip() or "Pendiente de documentar."
    if fn.get("devuelve"):
        doc += f"\n\nDevuelve: {fn['devuelve']}"
    if fn["ejemplos"]:
        doc += "\n\nEjemplos:\n" + "\n".join(f"- {e}" for e in fn["ejemplos"])
    doc = textwrap.indent(doc, "    ").lstrip()
    return f'def {fn["firma"]}:\n    """{doc}\n    """\n    raise NotImplementedError\n'


def crear_estructura(ctx: ToolContext, plan: Any, contexto: str = "") -> dict[str, Any]:
    """Crea paquete, módulos con stubs (anclajes) y ficheros de test vacíos. No sobrescribe nada."""
    if not isinstance(plan, dict) or not plan.get("ok"):
        return {"ok": False, "error": "no hay un plan válido"}
    paquete = plan["paquete"]
    if ctx.safe_path(paquete).exists():
        return {"ok": False, "error": f"'{paquete}/' ya existe en {ctx.project_root}; usa otro --project-root para no sobrescribir"}
    creados: list[str] = []

    def write(path: str, text: str) -> None:
        res = write_file(ctx, path, text)
        if not res["ok"]:
            raise RuntimeError(f"{path}: {res['error']}")
        creados.append(path)

    try:
        write(f"{paquete}/__init__.py", f'"""{plan.get("descripcion") or paquete}"""\n')
        by_mod: dict[str, list[dict[str, Any]]] = {}
        for fn in plan["funciones"]:
            by_mod.setdefault(fn["modulo"], []).append(fn)
        for mod, fns in by_mod.items():
            write(f"{paquete}/{mod}.py", f'"""Módulo {mod}."""\n\n\n' + "\n\n".join(_stub(fn) for fn in fns))
        if not ctx.safe_path("tests/__init__.py").exists():
            write("tests/__init__.py", "")
        for mod, fns in by_mod.items():
            names = ", ".join(fn["nombre"] for fn in fns)
            write(
                f"tests/test_{mod}.py",
                f'"""Tests de {paquete}.{mod}."""\n\nimport unittest\n\nfrom {paquete}.{mod} import {names}\n\n\n'
                f"class Test{_camel(mod)}(unittest.TestCase):\n    pass\n\n\n"
                'if __name__ == "__main__":\n    unittest.main()\n',
            )
        if contexto and not ctx.safe_path("CONTEXTO.md").exists():
            write("CONTEXTO.md", contexto)
    except RuntimeError as exc:
        return {"ok": False, "error": str(exc), "creados": creados}
    return {"ok": True, "error": None, "raiz": str(ctx.project_root), "creados": creados}


# --- Tests -------------------------------------------------------------------------


def _normalize_code(codigo: Any) -> tuple[ast.Module | None, str, str | None]:
    if not isinstance(codigo, str) or not codigo.strip():
        return None, "", "el código está vacío"
    text = textwrap.dedent(strip_code_fences(codigo)).strip("\n") + "\n"
    try:
        return ast.parse(text), text, None
    except SyntaxError as exc:
        return None, text, f"el código no compila (línea {exc.lineno}: {exc.msg})"


_DATOS_IMPORT = re.compile(r"^[ \t]*(?:import[ \t]+datos\b.*|from[ \t]+datos(?:\.\w+)*[ \t]+import[ \t].*)(?:\n|$)", re.M)
_DATOS_RUTA = re.compile(r"\bdatos(?:\.[A-Za-z_]\w*)+")


def quitar_datos(codigo: Any) -> tuple[Any, list[str]]:
    """ADR 0014: 'datos' es el nombre de las entradas del prompt; si el código no lo define, se elimina.

    datos.fn.calcular(1) -> calcular(1); import datos / from datos import x -> se quitan.
    """
    if not isinstance(codigo, str) or not re.search(r"\bdatos\b", codigo):
        return codigo, []
    try:
        tree = ast.parse(textwrap.dedent(strip_code_fences(codigo)))
    except SyntaxError:
        tree = None
    if tree is not None:
        for n in ast.walk(tree):
            if isinstance(n, ast.arg) and n.arg == "datos":
                return codigo, []
            if isinstance(n, ast.Name) and n.id == "datos" and isinstance(n.ctx, ast.Store):
                return codigo, []
            if isinstance(n, ast.ImportFrom) and not (n.module or "").startswith("datos"):
                if any((a.asname or a.name) == "datos" for a in n.names):
                    return codigo, []
            if isinstance(n, ast.Import) and any(a.asname == "datos" for a in n.names):
                return codigo, []
    cambios: list[str] = []
    nuevo = _DATOS_IMPORT.sub("", codigo)
    if nuevo != codigo:
        cambios.append("import de 'datos' eliminado")
    final = _DATOS_RUTA.sub(lambda m: m.group(0).split(".")[-1], nuevo)
    if final != nuevo:
        cambios.append("rutas 'datos.…' reescritas")
    return final, cambios


def _float_literal(node: ast.AST) -> bool:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        node = node.operand
    return isinstance(node, ast.Constant) and isinstance(node.value, float)


def normalizar_decimales(text: str) -> tuple[str, int]:
    """ADR 0014: self.assertEqual(x, 0.15) -> self.assertAlmostEqual(x, 0.15, places=6). Devuelve (texto, cambios)."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text, 0
    calls = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "assertEqual"
        and any(_float_literal(a) for a in n.args) and not any(k.arg in {"places", "delta"} for k in n.keywords)
    ]
    if not calls:
        return text, 0
    lines = [line.encode("utf-8") for line in text.splitlines(keepends=True)]
    # De atrás hacia delante para que las posiciones (en bytes) sigan siendo válidas.
    for call in sorted(calls, key=lambda c: (c.end_lineno, c.end_col_offset), reverse=True):
        row, col = call.end_lineno - 1, call.end_col_offset - 1  # posición del ')' final
        lines[row] = lines[row][:col] + b", places=6" + lines[row][col:]
        frow, fcol = call.func.end_lineno - 1, call.func.end_col_offset
        start = fcol - len("assertEqual")
        lines[frow] = lines[frow][:start] + b"assertAlmostEqual" + lines[frow][fcol:]
    return b"".join(lines).decode("utf-8"), len(calls)


def insertar_test(ctx: ToolContext, archivo: str, clase: str, funcion: str, codigo: Any) -> dict[str, Any]:
    """Valida uno o varios métodos test_* que usan la función y los inserta en la clase de test."""
    codigo, normalizaciones = quitar_datos(codigo)
    if isinstance(codigo, str) and isinstance(funcion, str):
        # ADR 0014: los modelos pequeños copian la ruta del prompt (datos.fn.calcular(...)); se reescribe a calcular(...).
        fixed = re.sub(rf"\b(?!self\.)(?:[A-Za-z_]\w*\.)+({re.escape(funcion)})\s*\(", r"\1(", codigo)
        if fixed != codigo:
            normalizaciones.append(f"llamadas '<ruta>.{funcion}(' → '{funcion}('")
            codigo = fixed
    tree, text, err = _normalize_code(codigo)
    if err:
        return {"ok": False, "error": err}
    text, cambios = normalizar_decimales(text)
    if cambios:
        normalizaciones.append(f"{cambios} assertEqual con decimales → assertAlmostEqual(places=6)")
        tree = ast.parse(text)
    body = tree.body
    if any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in body):  # ADR 0014: los imports sobran, se quitan
        normalizaciones.append("imports eliminados (el fichero de tests ya los tiene)")
        body = [n for n in body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    if len(body) == 1 and isinstance(body[0], ast.ClassDef):  # el LLM envolvió los tests en una clase
        normalizaciones.append("clase envolvente eliminada")
        body = body[0].body
    lines = text.splitlines(keepends=True)
    metodos: list[ast.FunctionDef] = []
    for node in body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            normalizaciones.append("imports eliminados (el fichero de tests ya los tiene)")
            continue
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            return {"ok": False, "error": "devuelve solo métodos cuyo nombre empiece por test_"}
        if not node.args.args or node.args.args[0].arg != "self":
            return {"ok": False, "error": f"el método {node.name} debe recibir self como primer parámetro"}
        metodos.append(node)
    if not metodos:
        return {"ok": False, "error": "no hay ningún método test_*"}
    if len(metodos) > MAX_TESTS_POR_FUNCION:  # ADR 0015: salida acotada, la impone la herramienta
        normalizaciones.append(f"se conservan los {MAX_TESTS_POR_FUNCION} primeros tests de {len(metodos)}")
        metodos = metodos[:MAX_TESTS_POR_FUNCION]
    if not any(isinstance(n, ast.Name) and n.id == funcion for m in metodos for n in ast.walk(m)):
        return {"ok": False, "error": f"los tests deben llamar a {funcion}(...)"}
    if not any(isinstance(n, ast.Attribute) and n.attr.startswith("assert") for m in metodos for n in ast.walk(m)):
        return {"ok": False, "error": "los tests deben usar self.assert... para comprobar resultados"}
    existentes = {b.path for b in parse_blocks(ctx.read_text(archivo), archivo)}
    for m in metodos:
        if f"{clase}.{m.name}" in existentes:
            return {"ok": False, "error": f"ya existe un test llamado {m.name}; usa otro nombre (por ejemplo test_{funcion}_casos)"}
    source = "\n\n".join(textwrap.dedent("".join(lines[_start(m) - 1 : m.end_lineno])) for m in metodos)
    res = insert_block(ctx, archivo, source, parent=clase)
    res["metodos"] = [m.name for m in metodos]
    res["normalizaciones"] = normalizaciones
    return res


def _start(node: ast.AST) -> int:
    decos = getattr(node, "decorator_list", None) or []
    return min([d.lineno for d in decos] + [node.lineno])


# --- Implementación y corrección -----------------------------------------------------------


def contexto_funcion(ctx: ToolContext, fn: Any) -> dict[str, Any]:
    """Contexto mínimo para implementar una función: su stub, sus tests y las firmas del módulo."""
    if not isinstance(fn, dict):
        return {"ok": False, "error": "falta la función"}
    stub = read_block(ctx, fn["archivo"], fn["nombre"])
    if not stub.get("found"):
        return {"ok": False, "error": stub.get("error")}
    test_text = ctx.read_text(fn["test_archivo"]) if ctx.safe_path(fn["test_archivo"]).is_file() else ""
    pattern = re.compile(rf"\b{re.escape(fn['nombre'])}\b")
    tests = [b.content for b in parse_blocks(test_text, fn["test_archivo"]) if b.kind == "method" and pattern.search(b.content)]
    otras = [b.signature for b in parse_blocks(ctx.read_text(fn["archivo"]), fn["archivo"]) if b.kind == "function" and b.path != fn["nombre"]]
    return {"ok": True, "stub": stub["content"], "hash": stub["hash"], "tests": tests, "otras_funciones": otras}


def _check_function(codigo: Any, nombre: str, arg_names: list[str] | None) -> tuple[str | None, str, list[str]]:
    """Valida que el código define la función 'nombre'. Devuelve (error, código_función, imports_extraídos)."""
    tree, text, err = _normalize_code(codigo)
    if err:
        return err, "", []
    lines = text.splitlines(keepends=True)
    imports = [ast.unparse(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    defs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    otros = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef))
             and not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    target = [n for n in defs if n.name == nombre]
    if not target:
        return f"el código debe definir la función {nombre}", "", []
    if len(defs) > 1 or otros:
        return f"devuelve solo la función {nombre} (sin otras funciones, clases ni código suelto)", "", []
    node = target[0]
    if arg_names is not None and _arg_names(node) != arg_names:
        return f"la función debe mantener los parámetros {arg_names}; tiene {_arg_names(node)}", "", []
    if any(isinstance(n, ast.Raise) and n.exc is not None and "NotImplementedError" in ast.unparse(n.exc) for n in ast.walk(node)):
        return "la función sigue lanzando NotImplementedError; impleméntala", "", []
    return None, "".join(lines[_start(node) - 1 : node.end_lineno]), imports


def implementar_funcion(ctx: ToolContext, archivo: str, funcion: str, codigo: Any, imports: Any = None, expected_hash: str | None = None) -> dict[str, Any]:
    """Sustituye el stub por la implementación, si mantiene nombre y parámetros y compila."""
    stub = read_block(ctx, archivo, funcion)
    if not stub.get("found"):
        return {"ok": False, "error": stub.get("error")}
    stub_node = ast.parse(textwrap.dedent(stub["content"])).body[0]
    codigo, normalizaciones = quitar_datos(codigo)
    err, source, extra_imports = _check_function(codigo, funcion, _arg_names(stub_node))  # type: ignore[arg-type]
    if err:
        return {"ok": False, "error": err}
    lines = [i for i in (list(imports) if isinstance(imports, list) else []) + extra_imports if isinstance(i, str) and i.strip()]
    if lines:
        imp = ensure_imports(ctx, archivo, lines)
        if not imp["ok"]:
            return {"ok": False, "error": f"imports: {imp['error']}"}
    # Añadir imports mueve las líneas del bloque pero no su contenido: el hash esperado sigue valiendo.
    res = replace_block(ctx, archivo, funcion, source, expected_hash=expected_hash)
    res["archivo"] = archivo
    res["normalizaciones"] = normalizaciones
    return res


def contexto_fallo(ctx: ToolContext, fallo: Any, funciones: Any = None) -> dict[str, Any]:
    """Bloques implicados en un test que falla: el test y la función que prueba (desde la traza o por nombre)."""
    if not isinstance(fallo, dict):
        return {"ok": False, "error": "no hay fallo"}
    info: dict[str, Any] = {
        "ok": True,
        "test": fallo.get("test"),
        "mensaje": fallo.get("mensaje", "")[-1200:],
        "grupo_tamano": fallo.get("grupo_tamano", 1),
        "otros_fallos": fallo.get("otros_fallos", []),
    }
    # Línea exacta que falla (en el test y, si la hay, en la implementación): un test puede tener muchas aserciones.
    for frame in reversed(fallo.get("traza", [])):
        key = "linea_que_falla" if frame["file"] == fallo.get("test_archivo") else "linea_impl_que_falla"
        if key in info:
            continue
        try:
            source_lines = ctx.read_text(frame["file"]).splitlines()
            info[key] = source_lines[frame["line"] - 1].strip()
        except (OSError, IndexError, ToolError):
            pass
    test_code = ""
    if fallo.get("test_archivo") and fallo.get("test_bloque"):
        tb = read_block(ctx, fallo["test_archivo"], fallo["test_bloque"])
        if tb.get("found"):
            test_code = tb["content"]
            info.update(test_archivo=fallo["test_archivo"], test_bloque=tb["path"], test_codigo=tb["content"], test_hash=tb["hash"])
    impl_archivo, impl_bloque = fallo.get("impl_archivo"), fallo.get("impl_bloque")
    fns = funciones if isinstance(funciones, list) else []
    if not impl_bloque or (impl_archivo or "").startswith("tests/"):
        impl_archivo = impl_bloque = None
        for fn in fns:  # el fallo es una aserción en el test: la función probada es la que el test llama
            if re.search(rf"\b{re.escape(fn['nombre'])}\s*\(", test_code):
                impl_archivo, impl_bloque = fn["archivo"], fn["nombre"]
                break
    if impl_archivo and impl_bloque:
        ib = read_block(ctx, impl_archivo, impl_bloque)
        if ib.get("found"):
            info.update(impl_archivo=impl_archivo, impl_bloque=ib["path"], impl_codigo=ib["content"], impl_hash=ib["hash"])
            fn = next((f for f in fns if f["nombre"] == ib["path"].split(".")[-1]), None)
            if fn:
                info.update(descripcion=fn["descripcion"], devuelve=fn.get("devuelve", ""), ejemplos=fn["ejemplos"])
    return info


def _funcion_probada(ctx: ToolContext, fallo: dict[str, Any], nombres: list[str]) -> str:
    """Función del plan a la que corresponde un fallo: la de la traza o la que llama el test."""
    impl = fallo.get("impl_bloque")
    if impl and not (fallo.get("impl_archivo") or "").startswith("tests/"):
        return impl.split(".")[-1]
    if fallo.get("test_archivo") and fallo.get("test_bloque"):
        tb = read_block(ctx, fallo["test_archivo"], fallo["test_bloque"])
        if tb.get("found"):
            for nombre in nombres:
                if re.search(rf"\b{re.escape(nombre)}\s*\(", tb["content"]):
                    return nombre
    return fallo.get("test", "?")


def elegir_fallo(ctx: ToolContext, pruebas: Any, historial: Any = None, funciones: Any = None) -> dict[str, Any] | None:
    """Agrupa los fallos por función probada y elige el grupo menos intentado y más numeroso (ADR 0015)."""
    fallos = pruebas.get("fallos", []) if isinstance(pruebas, dict) else []
    if not fallos:
        return None
    nombres = [f["nombre"] for f in funciones] if isinstance(funciones, list) else []
    grupos: dict[str, list[dict[str, Any]]] = {}
    for f in fallos:
        grupos.setdefault(_funcion_probada(ctx, f, nombres), []).append(f)
    intentos = list(historial) if isinstance(historial, list) else []
    orden = list(grupos)
    grupo = min(orden, key=lambda g: (intentos.count(g), -len(grupos[g]), orden.index(g)))
    elegido = dict(grupos[grupo][0])
    elegido["grupo"] = grupo
    elegido["grupo_tamano"] = len(grupos[grupo])
    elegido["grupos_sin_intentar"] = sum(1 for g in grupos if intentos.count(g) == 0)  # ADR 0016
    elegido["otros_fallos"] = [
        {"test": f["test"].split(".")[-1], "mensaje": (f.get("mensaje") or "").strip().splitlines()[-1][:200] if f.get("mensaje") else ""}
        for f in grupos[grupo][1:4]
    ]
    return elegido


def aplicar_correccion(ctx: ToolContext, info: Any, objetivo: Any, codigo: Any, imports: Any = None) -> dict[str, Any]:
    """Aplica la corrección propuesta al bloque de implementación o al de test, con hash esperado."""
    if not isinstance(info, dict) or not info.get("ok"):
        return {"ok": False, "error": "no hay contexto del fallo"}
    codigo, normalizaciones = quitar_datos(codigo)
    if objetivo == "implementacion":
        if not info.get("impl_bloque"):
            return {"ok": False, "error": "no se localizó la implementación; corrige el test"}
        nombre = info["impl_bloque"].split(".")[-1]
        current = ast.parse(textwrap.dedent(info["impl_codigo"])).body[0]
        err, source, extra = _check_function(codigo, nombre, _arg_names(current))  # type: ignore[arg-type]
        if err:
            return {"ok": False, "error": err}
        lines = [i for i in (list(imports) if isinstance(imports, list) else []) + extra if isinstance(i, str) and i.strip()]
        expected = info["impl_hash"]
        if lines:
            imp = ensure_imports(ctx, info["impl_archivo"], lines)
            if not imp["ok"]:
                return {"ok": False, "error": f"imports: {imp['error']}"}
        res = replace_block(ctx, info["impl_archivo"], info["impl_bloque"], source, expected_hash=expected)
        res.update(archivo=info["impl_archivo"], objetivo="implementacion", test=info.get("test"), normalizaciones=normalizaciones)
        return res
    if objetivo == "test":
        if not info.get("test_bloque"):
            return {"ok": False, "error": "no se localizó el test; corrige la implementación"}
        tree, text, err = _normalize_code(codigo)
        if err:
            return {"ok": False, "error": err}
        text, cambios = normalizar_decimales(text)
        if cambios:
            tree = ast.parse(text)
        nombre = info["test_bloque"].split(".")[-1]
        body = tree.body[0].body if len(tree.body) == 1 and isinstance(tree.body[0], ast.ClassDef) else tree.body
        defs = [n for n in body if isinstance(n, ast.FunctionDef) and n.name == nombre]
        if len(defs) != 1:
            return {"ok": False, "error": f"devuelve solo el método {nombre} corregido"}
        lines = text.splitlines(keepends=True)
        source = textwrap.dedent("".join(lines[_start(defs[0]) - 1 : defs[0].end_lineno]))
        res = replace_block(ctx, info["test_archivo"], info["test_bloque"], source, expected_hash=info["test_hash"])
        res.update(archivo=info["test_archivo"], objetivo="test", test=info.get("test"), normalizaciones=normalizaciones)
        return res
    return {"ok": False, "error": f"objetivo debe ser 'implementacion' o 'test', no {objetivo!r}"}


# --- Red de negocio del proyecto (ADR 0011) ----------------------------------------------------

_ALLOWED_TYPES = {"number": (int, float), "string": (str,), "boolean": (bool,)}


def _coerce(value: Any, tipo: str) -> Any:
    if tipo == "number" and isinstance(value, str):
        try:
            return float(value) if "." in value else int(value)
        except ValueError:
            return value
    if tipo == "boolean" and isinstance(value, str) and value.lower() in {"true", "false"}:
        return value.lower() == "true"
    return value


def construir_celula_regla(ctx: ToolContext, regla_id: str, descripcion: str, hechos: Any, condicion: Any, si_cumple: Any, si_incumple: Any) -> dict[str, Any]:
    """Monta y valida la célula JSON de una regla a partir de las piezas que propone el LLM."""
    if not isinstance(hechos, list) or not hechos:
        return {"ok": False, "error": "hechos debe ser una lista con al menos un dato"}
    ejemplos: dict[str, Any] = {}
    normalizaciones: list[str] = []
    for i, h in enumerate(hechos):
        if not isinstance(h, dict):
            return {"ok": False, "error": f"hechos[{i}] debe ser un objeto"}
        clave, tipo = h.get("clave"), h.get("tipo")
        if isinstance(clave, str) and not _FACT_KEY.match(clave):  # normalización determinista (ADR 0014)
            partes = [normalize_ident(p) for p in clave.split(".")]
            fija = ".".join(p for p in partes if p)
            if _FACT_KEY.match(fija):
                normalizaciones.append(f"{clave} → {fija}")
                if isinstance(condicion, str):
                    condicion = condicion.replace(clave, fija)
                clave = fija
        if not isinstance(clave, str) or not _FACT_KEY.match(clave):
            return {"ok": False, "error": f"clave '{clave}' inválida: usa entidad.atributo en snake_case (p. ej. pedido.total)"}
        if clave.split(".")[0] == regla_id:
            return {"ok": False, "error": f"la clave '{clave}' no puede empezar por el id de la regla"}
        if tipo not in _ALLOWED_TYPES:
            return {"ok": False, "error": f"tipo de {clave} debe ser number, string o boolean"}
        valor = _coerce(h.get("ejemplo"), tipo)
        if not isinstance(valor, _ALLOWED_TYPES[tipo]) or (tipo == "number" and isinstance(valor, bool)):
            return {"ok": False, "error": f"el ejemplo de {clave} debe ser de tipo {tipo}; recibido {valor!r}"}
        ejemplos[clave] = valor
    if not isinstance(condicion, str) or not condicion.strip():
        return {"ok": False, "error": "falta la condición"}
    original = condicion
    condicion = re.sub(r"\s*\|\|\s*", " or ", condicion)
    condicion = re.sub(r"\s*&&\s*", " and ", condicion)
    condicion = re.sub(r"===", "==", condicion)
    condicion = re.sub(r"!==", "!=", condicion)
    condicion = re.sub(r"!(?!=)\s*", "not ", condicion)
    if condicion != original:  # ADR 0014: sintaxis de otros lenguajes, normalizada
        normalizaciones.append(f"condición: '{original}' → '{condicion}'")
    try:
        compile_expr(condicion)
        usadas = referenced_facts(condicion)
    except ExprError as exc:
        return {"ok": False, "error": f"condición inválida: {exc}"}
    faltan = [k for k in usadas if k not in ejemplos]
    if faltan:
        return {"ok": False, "error": f"la condición usa {faltan}, que no están en hechos {sorted(ejemplos)}"}
    try:
        resultado = evaluate(condicion, ejemplos)
    except ExprError as exc:
        return {"ok": False, "error": f"la condición falla con los ejemplos: {exc}"}
    if not isinstance(resultado, bool):
        return {"ok": False, "error": f"la condición debe dar true/false; con los ejemplos da {resultado!r}"}
    for name, text in (("si_cumple", si_cumple), ("si_incumple", si_incumple)):
        if not isinstance(text, str) or not text.strip() or "{" in text or "}" in text:
            return {"ok": False, "error": f"{name} debe ser un texto no vacío y sin llaves"}

    cell = {
        "id": regla_id,
        "description": descripcion,
        "checks": [{"id": "cumple", "expr": condicion}],
        "conclusion": f"{{{json.dumps(si_cumple.strip(), ensure_ascii=False)} if {regla_id}.cumple else {json.dumps(si_incumple.strip(), ensure_ascii=False)}}}",
    }
    res = write_file(ctx, f"brain/cells/{regla_id}.json", json.dumps(cell, ensure_ascii=False, indent=2), overwrite=True)
    if not res["ok"]:
        return res
    hechos_path = ctx.safe_path("brain/hechos.json")
    todos = json.loads(hechos_path.read_text(encoding="utf-8")) if hechos_path.is_file() else {}
    todos.update(ejemplos)
    write_file(ctx, "brain/hechos.json", json.dumps(todos, ensure_ascii=False, indent=2, sort_keys=True), overwrite=True)
    return {"ok": True, "error": None, "archivo": f"brain/cells/{regla_id}.json", "resultado_ejemplo": resultado, "normalizaciones": normalizaciones}


def cerrar_red(ctx: ToolContext, paquete: str, descripcion: str = "") -> dict[str, Any]:
    """Escribe domain.json y la célula raíz, valida el dominio con load_domain y lo ejecuta."""
    from braincontext import Engine, SpecError, load_domain

    cells_dir = ctx.safe_path("brain/cells")
    reglas = sorted(p.stem for p in cells_dir.glob("*.json") if p.stem != "evaluar_reglas") if cells_dir.is_dir() else []
    if not reglas:
        return {"ok": False, "error": "no se generó ninguna célula de regla"}
    hechos_path = ctx.safe_path("brain/hechos.json")
    hechos = json.loads(hechos_path.read_text(encoding="utf-8")) if hechos_path.is_file() else {}
    cumplen = ", ".join(f"(1 if {r}.cumple else 0)" for r in reglas)
    root = {
        "id": "evaluar_reglas",
        "description": f"Raíz generada: evalúa las reglas de negocio de {paquete}.",
        "conclusion": f"Evaluando {len(reglas)} reglas de negocio de {paquete}.",
        "edges": {"mode": "all", "to": reglas},
        "summary": f"{{sum([{cumplen}])}} de {len(reglas)} reglas se cumplen con los datos actuales.",
    }
    domain = {
        "name": f"{paquete}_reglas",
        "description": descripcion or f"Reglas de negocio de {paquete} (generado por dev_python).",
        "entry": "evaluar_reglas",
        "facts": hechos,
    }
    write_file(ctx, "brain/cells/evaluar_reglas.json", json.dumps(root, ensure_ascii=False, indent=2), overwrite=True)
    write_file(ctx, "brain/domain.json", json.dumps(domain, ensure_ascii=False, indent=2), overwrite=True)
    try:
        loaded = load_domain(ctx.safe_path("brain"))
    except SpecError as exc:
        return {"ok": False, "error": "red inválida: " + "; ".join(exc.errors)}
    result = Engine(loaded).run()
    return {"ok": not result.errors, "error": "; ".join(result.errors) or None, "reglas": reglas, "informe": result.report(), "ruta": str(ctx.safe_path("brain"))}


def register(registry: ToolRegistry) -> None:
    registry.register("validar_plan", validar_plan)
    registry.register("contexto_funcion", contexto_funcion)
    registry.register("contexto_fallo", contexto_fallo)
    registry.register("elegir_fallo", elegir_fallo)
    registry.register("crear_estructura", crear_estructura, effect="write")
    registry.register("insertar_test", insertar_test, effect="write")
    registry.register("implementar_funcion", implementar_funcion, effect="write")
    registry.register("aplicar_correccion", aplicar_correccion, effect="write")
    registry.register("construir_celula_regla", construir_celula_regla, effect="write")
    registry.register("cerrar_red", cerrar_red, effect="write")
