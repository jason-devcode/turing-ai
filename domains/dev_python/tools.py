"""Herramientas del dominio dev_python (ADR 0010, 0011).

Validan y normalizan lo que propone el LLM ANTES de tocar ficheros, y devuelven errores
como datos para que el bucle correspondiente se los pase al LLM en el siguiente intento.
"""

from __future__ import annotations

import ast
import json
import keyword
import re
import shlex
import sys
import textwrap
import unicodedata
from typing import Any

from braincontext.blocks import find_block, parse_blocks, strip_code_fences
from braincontext.codetools import ensure_imports, insert_block, read_block, replace_block, run_tests, write_file
from braincontext.expr import ExprError, MissingFact, compile_expr, evaluate, referenced_facts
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


def _firma_normalizada(fn: dict[str, Any]) -> str | None:
    node, err = _parse_signature(str(fn.get("firma", "")))
    if err or node is None:
        return None
    node.name = "_"
    return ast.unparse(node.args) + "->" + (ast.unparse(node.returns) if node.returns is not None else "")


def _fusionar_modulos(modulos: Any, normalizaciones: list[str]) -> Any:
    """ADR 0014/0021: módulos con el mismo nombre (normalizado) se fusionan en uno."""
    if not isinstance(modulos, list):
        return modulos
    fusionados: list[Any] = []
    por_nombre: dict[str, dict[str, Any]] = {}
    for mod in modulos:
        nombre = normalize_ident(mod.get("nombre")) if isinstance(mod, dict) else None
        if nombre and nombre in por_nombre and isinstance(mod.get("funciones"), list):
            destino = por_nombre[nombre]
            destino["funciones"] = list(destino.get("funciones") or []) + list(mod["funciones"])
            normalizaciones.append(f"módulo '{nombre}' repetido: se fusionan sus funciones")
            continue
        if nombre and isinstance(mod, dict):
            mod = dict(mod)
            por_nombre[nombre] = mod
        fusionados.append(mod)
    return fusionados


def _fusionar_variantes(modulos: Any, limite: int, normalizaciones: list[str]) -> Any:
    """H021: si el plan supera el límite, una función que es variante por nombre de otra
    (calcular_con_iva_negativo de calcular_con_iva) se fusiona con la base (su descripción se añade a la base)."""
    if not isinstance(modulos, list):
        return modulos
    modulos = [dict(m, funciones=[dict(f) for f in m.get("funciones") or [] if isinstance(f, dict)]) if isinstance(m, dict) else m for m in modulos]
    todas = [(m, f) for m in modulos if isinstance(m, dict) for f in m["funciones"]]
    if len(todas) <= limite:
        return modulos
    nombres = {normalize_ident(f.get("nombre")): (m, f) for m, f in todas if normalize_ident(f.get("nombre"))}
    for nombre in sorted(nombres, key=len, reverse=True):
        if len([1 for m in modulos if isinstance(m, dict) for _ in m["funciones"]]) <= limite:
            break
        base = next((b for b in sorted(nombres, key=len, reverse=True) if b != nombre and nombre.startswith(b + "_") and b in nombres), None)
        if base is None:
            continue
        mod_v, variante = nombres.pop(nombre)
        _, fn_base = nombres[base]
        extra = str(variante.get("descripcion") or "").strip()
        if extra:
            fn_base["descripcion"] = (str(fn_base.get("descripcion") or "").rstrip(". ") + ". Además: " + extra).strip()
        mod_v["funciones"] = [f for f in mod_v["funciones"] if f is not variante]
        normalizaciones.append(f"función '{nombre}' fusionada en '{base}' (variante de la misma función; límite de {limite})")
    return [m for m in modulos if not isinstance(m, dict) or m["funciones"]]


def _deduplicar_funciones(modulos: Any, normalizaciones: list[str]) -> Any:
    """ADR 0014: una función repetida con la misma firma en varios módulos se deja solo en el más afín por nombre."""
    if not isinstance(modulos, list):
        return modulos
    apariciones: dict[str, list[tuple[int, int]]] = {}
    for i, mod in enumerate(modulos):
        if isinstance(mod, dict) and isinstance(mod.get("funciones"), list):
            for j, fn in enumerate(mod["funciones"]):
                if isinstance(fn, dict) and normalize_ident(fn.get("nombre")):
                    apariciones.setdefault(normalize_ident(fn["nombre"]), []).append((i, j))
    quitar: set[tuple[int, int]] = set()
    for nombre, lugares in apariciones.items():
        if len(lugares) < 2:
            continue
        firmas = {_firma_normalizada(modulos[i]["funciones"][j]) for i, j in lugares}
        if len(firmas) != 1 or None in firmas:
            continue  # firmas distintas: es un conflicto real, lo reporta validar_plan
        raices = {t[:5] for t in nombre.split("_") if len(t) >= 4}

        def afinidad(lugar: tuple[int, int]) -> tuple[bool, int, int]:
            mod = modulos[lugar[0]]
            mod_raices = {t[:5] for t in (normalize_ident(mod.get("nombre")) or "").split("_") if len(t) >= 4}
            unica = len(mod["funciones"]) == 1  # quitarla dejaría el módulo vacío
            return (not unica, -len(raices & mod_raices), lugares.index(lugar))

        elegido = min(lugares, key=afinidad)
        quitar |= {l for l in lugares if l != elegido}
        normalizaciones.append(f"función '{nombre}' repetida en {len(lugares)} módulos: se deja en '{normalize_ident(modulos[elegido[0]].get('nombre'))}'")
    if not quitar:
        return modulos
    return [
        {**mod, "funciones": [fn for j, fn in enumerate(mod["funciones"]) if (i, j) not in quitar]}
        if isinstance(mod, dict) and isinstance(mod.get("funciones"), list) else mod
        for i, mod in enumerate(modulos)
    ]


_SEPARADORES = re.compile(r"\s*(?:→|=>)\s*")
_EXCEPCION = re.compile(r"^(?:raises?|lanza|levanta|error:?)?\s*([A-Z]\w*(?:Error|Exception))\s*$", re.I)


def parse_ejemplo(texto: Any, nombre: str, node: ast.FunctionDef) -> tuple[dict[str, Any] | None, str | None]:
    """ADR 0019: 'f(1, 2) -> 3' -> {'llamada': 'f(1, 2)', 'esperado': 3} | {'llamada': ..., 'excepcion': 'ValueError'}."""
    if not isinstance(texto, str):
        return None, f"ejemplo {texto!r} no es texto"
    limpio = _SEPARADORES.sub(" -> ", texto.strip())
    if "->" not in limpio:
        return None, f"ejemplo '{texto}' sin '->'; usa el formato {nombre}(argumentos) -> resultado"
    izquierda, derecha = (p.strip() for p in limpio.rsplit("->", 1))
    try:
        call = ast.parse(izquierda, mode="eval").body
    except SyntaxError:
        return None, f"ejemplo '{texto}': la llamada no es Python válido"
    if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id != nombre and normalize_ident(call.func.id) == nombre:
        call.func.id = nombre  # el ejemplo sigue la normalización del nombre (ADR 0014)
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == nombre):
        return None, f"ejemplo '{texto}': la parte izquierda debe ser una llamada a {nombre}(...)"
    try:
        for valor in [*call.args, *(k.value for k in call.keywords)]:
            ast.literal_eval(valor)
    except (ValueError, SyntaxError, TypeError):
        return None, f"ejemplo '{texto}': los argumentos deben ser valores literales (números, textos, listas, diccionarios)"
    a = node.args
    posicionales = a.posonlyargs + a.args
    obligatorios = len(posicionales) - len(a.defaults)
    n = len(call.args) + len(call.keywords)
    if (n < obligatorios or (n > len(posicionales) + len(a.kwonlyargs) and not a.vararg and not a.kwarg)):
        return None, f"ejemplo '{texto}': {n} argumentos, pero la firma de {nombre} espera {obligatorios} obligatorios"
    if m := _EXCEPCION.match(derecha):
        exc = m.group(1)
        import builtins
        if not (isinstance(getattr(builtins, exc, None), type) and issubclass(getattr(builtins, exc), BaseException)):
            return None, f"ejemplo '{texto}': '{exc}' no es una excepción integrada de Python (usa ValueError, TypeError…)"
        return {"llamada": ast.unparse(call), "excepcion": exc}, None
    try:
        esperado = ast.literal_eval(derecha)
        return {"llamada": ast.unparse(call), "esperado": esperado}, None
    except (ValueError, SyntaxError, TypeError):
        pass
    # ADR 0020: el resultado es una fórmula; el LLM formula y el motor calcula.
    try:
        esperado = evaluate(derecha, {})
    except MissingFact as exc:
        return None, f"ejemplo '{texto}': la fórmula solo puede usar números ('{exc.key}' no lo es); escribe los valores de la llamada, por ejemplo area_rectangulo(3.0, 4.0) -> 3.0 * 4.0"
    except ExprError as exc:
        return None, f"ejemplo '{texto}': el resultado '{derecha}' no es un valor, una excepción ni una fórmula válida ({exc})"
    if isinstance(esperado, float) and esperado != esperado:  # NaN
        return None, f"ejemplo '{texto}': la fórmula no da un número"
    return {"llamada": ast.unparse(call), "esperado": esperado, "formula": derecha}, None


_FUNCIONES_FORMULA = {"round", "min", "max", "abs", "sum", "len", "int", "float", "str"}


def _validar_formula(formula: str, params: list[str], nombres_plan: set[str]) -> str | None:
    """ADR 0028: la fórmula es una expresión que solo usa parámetros, funciones del plan, literales y funciones básicas."""
    try:
        tree = ast.parse(formula, mode="eval")
    except SyntaxError as exc:
        return f"no es una expresión Python válida ({exc.msg})"
    for n in ast.walk(tree):
        if isinstance(n, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.Attribute, ast.NamedExpr)):
            return f"usa una construcción no permitida ({type(n).__name__})"
    desconocidos = sorted({n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} - set(params) - nombres_plan - _FUNCIONES_FORMULA)
    if desconocidos:
        return f"usa nombres que no son parámetros ni funciones del sistema: {desconocidos}"
    return None


class _NoVerificable(Exception):
    """El ejemplo no se puede evaluar (función sin fórmula, ciclo…): no se comprueba, nunca se rechaza por ello."""


_BASICAS = {n: getattr(__import__("builtins"), n) for n in _FUNCIONES_FORMULA}


def _verificar_formulas(funciones: list[dict[str, Any]]) -> list[tuple[dict[str, Any], str]]:
    """ADR 0032: evalúa la fórmula de cada función con los ejemplos de esa función. Las llamadas a otras funciones del
    plan se evalúan con sus propias fórmulas. Devuelve (función, motivo) de cada fórmula que contradice un ejemplo."""
    formulas: dict[str, tuple[list[str], str]] = {}
    nodos: dict[str, ast.FunctionDef] = {}
    for fn in funciones:
        nodo, _ = _parse_signature(fn["firma"])
        if nodo is None:
            continue
        nodos[fn["nombre"]] = nodo
        if fn.get("tipo") == "calculo" and fn.get("formula"):
            formulas[fn["nombre"]] = (_arg_names(nodo), fn["formula"])

    def llamar(nombre: str, args: tuple[Any, ...], kwargs: dict[str, Any], pila: tuple[str, ...]) -> Any:
        if nombre not in formulas or nombre in pila:
            raise _NoVerificable(nombre)
        params, formula = formulas[nombre]
        if len(args) > len(params) or set(kwargs) - set(params):
            raise _NoVerificable(nombre)
        entorno: dict[str, Any] = dict(_BASICAS)
        entorno.update({otra: (lambda *a, _n=otra, **k: llamar(_n, a, k, pila + (nombre,))) for otra in nodos})
        entorno.update(zip(params, args))
        entorno.update(kwargs)
        if set(params) - set(entorno):
            raise _NoVerificable(nombre)  # faltan argumentos (valores por defecto no evaluables aquí)
        # Seguro: _validar_formula ya rechazó atributos, lambdas, comprensiones y nombres no permitidos.
        return eval(compile(ast.parse(formula, mode="eval"), "<formula>", "eval"), {"__builtins__": {}}, entorno)

    errores: list[tuple[dict[str, Any], str]] = []
    for fn in funciones:
        nombre = fn["nombre"]
        if nombre not in formulas:
            continue
        for texto in fn.get("ejemplos") or []:
            caso, err = parse_ejemplo(texto, nombre, nodos[nombre])
            if err or caso is None or "esperado" not in caso:
                continue  # ejemplos de excepciones o no literales: no se comprueban
            call = ast.parse(caso["llamada"], mode="eval").body
            args = tuple(ast.literal_eval(a) for a in call.args)
            kwargs = {k.arg: ast.literal_eval(k.value) for k in call.keywords if k.arg}
            try:
                obtenido = llamar(nombre, args, kwargs, ())
            except _NoVerificable:
                continue
            except Exception:  # noqa: BLE001 — p. ej. TypeError con argumentos raros: no verificable
                continue
            if not _coincide(obtenido, caso["esperado"]):
                errores.append((fn, f"'{fn['formula']}' da {obtenido!r} para {caso['llamada']}, pero su ejemplo dice "
                                    f"{caso['esperado']!r} (los ejemplos, que vienen del contexto, mandan)"))
                break
    return errores


def _coincide(obtenido: Any, esperado: Any) -> bool:
    """Igualdad con tolerancia de medio céntimo para decimales (las fórmulas pueden no redondear, ADR 0020)."""
    if isinstance(obtenido, (int, float)) and isinstance(esperado, (int, float)) and not isinstance(obtenido, bool):
        return abs(obtenido - esperado) <= 0.006
    if isinstance(obtenido, (list, tuple)) and isinstance(esperado, (list, tuple)):
        return len(obtenido) == len(esperado) and all(_coincide(a, b) for a, b in zip(obtenido, esperado))
    return obtenido == esperado


_TITULO = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def _secciones(texto: str) -> list[tuple[int, str, int, int]]:
    """(nivel, título, línea de inicio, línea de fin) de cada sección de un texto Markdown; la sección llega hasta el
    siguiente título de su mismo nivel o superior (incluye sus subsecciones)."""
    lineas = str(texto or "").splitlines()
    titulos = [(i, len(m.group(1)), m.group(2).strip()) for i, l in enumerate(lineas) if (m := _TITULO.match(l))]
    out = []
    for k, (i, nivel, titulo) in enumerate(titulos):
        fin = next((j for j, n, _ in titulos[k + 1:] if n <= nivel), len(lineas))
        out.append((nivel, titulo, i, fin))
    return out


def secciones_contexto(ctx: ToolContext, texto: Any) -> dict[str, Any]:
    """ADR 0040: títulos de las secciones del contexto del usuario (para elegir con enum_from la de cada función)."""
    return {"titulos": list(dict.fromkeys(t for _, t, _, _ in _secciones(str(texto or ""))))}


def seccion_del_contexto(texto: Any, titulo: Any) -> str:
    """ADR 0040: el texto de la sección con ese título (con sus subsecciones), o '' si no existe."""
    lineas = str(texto or "").splitlines()
    for _, t, inicio, fin in _secciones(str(texto or "")):
        if t == str(titulo or "").strip():
            return "\n".join(lineas[inicio:fin]).strip()
    return ""


TIPOS_FUNCION = ("calculo", "entrada_salida")


_SIN_EFECTO = {"", "nada", "nada (none)", "none", "ninguno", "ninguna", "no", "n/a", "-", "sin efecto", "sin efectos", "no tiene"}


def _efecto_real(efecto: str) -> str:
    """Las formas de decir «ninguno» ('nada (None)', 'ninguno', '') no son un efecto."""
    return "" if efecto.strip().strip(".").lower() in _SIN_EFECTO else efecto.strip()


def _tipo_funcion(tipo: Any, efecto: str) -> str:
    """ADR 0030: el tipo lo decide el motor a partir de lo que el modelo describe: si la función tiene un efecto
    (lee o escribe fuera), es de entrada_salida aunque la etiqueta diga 'calculo' (el modelo etiqueta mal, pero
    describe bien el efecto). La etiqueta solo cuenta cuando no hay efecto."""
    if _efecto_real(efecto):
        return "entrada_salida"
    t = normalize_ident(tipo) if isinstance(tipo, str) else None
    return t if t in TIPOS_FUNCION else "calculo"


ARQUETIPOS = ("biblioteca", "cli")
FIRMA_MAIN = "main(argv: list[str]) -> int"
CONTRATO_ARGS = ("args son las palabras que siguen a la orden (por ejemplo, para 'alta A1 Mesa 50 3', args es "
                 "['A1', 'Mesa', '50', '3']).")
MENSAJE_ORDEN_NO_VALIDA = "Orden no válida"
CONTRATO_ARGV = ("argv son las palabras de la orden SIN el nombre del programa: argv[0] es la orden "
                 "(por ejemplo, para 'alta A1 Mesa 50 3', argv es ['alta', 'A1', 'Mesa', '50', '3']).")


def _seccion_que_menciona(contexto: str, palabra: str) -> str:
    """El título de la sección más concreta del contexto que menciona `palabra` (entre comillas invertidas)."""
    lineas = contexto.splitlines()
    candidatas = [(fin - inicio, t) for _, t, inicio, fin in _secciones(contexto) if f"`{palabra}" in "\n".join(lineas[inicio:fin])]
    return min(candidatas)[1] if candidatas else ""


def _ordenes_del_motor(fns: list[dict[str, Any]], ordenes: Any, contexto: str, normalizaciones: list[str]) -> int:
    """ADR 0036: el modelo da la lista de órdenes; el motor crea las funciones orden_<palabra> que falten. Cada palabra
    debe aparecer en la especificación de la CLI (la sección del contexto que el planificador eligió para main, o todo
    el contexto si no la hay): una orden que solo sale en un escenario, por ejemplo como orden no válida, no cuenta.
    Devuelve cuántas funciones ha creado."""
    main = next((f for f in fns if normalize_ident(f.get("nombre")) == "main"), None)
    especificacion = seccion_del_contexto(contexto, main.get("seccion")) if main and main.get("seccion") else ""
    contexto = especificacion or contexto
    existentes = {normalize_ident(f.get("nombre")) for f in fns}
    creadas = 0
    for orden in ordenes if isinstance(ordenes, list) else []:
        palabra = normalize_ident(str(orden).strip().strip("`").split()[0]) if str(orden).strip() else None
        if not palabra or f"orden_{palabra}" in existentes:
            continue
        if f"`{palabra}" not in contexto:
            normalizaciones.append(f"arquetipo cli: orden '{orden}' descartada (no aparece en la especificación de la CLI)")
            continue
        fns.append({"nombre": f"orden_{palabra}",
                    "descripcion": f"Ejecuta la orden `{palabra}` exactamente como la describe la especificación del usuario.",
                    "seccion": _seccion_que_menciona(contexto, palabra)})
        existentes.add(f"orden_{palabra}")
        creadas += 1
        normalizaciones.append(f"arquetipo cli: el motor crea orden_{palabra}")
    return creadas


def _aplicar_arquetipo_cli(modulos: Any, normalizaciones: list[str], ordenes: Any = None, contexto: str = "") -> tuple[Any, int]:
    """ADR 0034: en una aplicación de línea de órdenes, la interfaz la fija el motor: cli.main(argv: list[str]) -> int.
    El modelo describe qué hace; el nombre, el módulo y la firma no los elige él. Devuelve (módulos, se_añadió_main)."""
    if not isinstance(modulos, list):
        return modulos, False
    # La ubicación de main es del arquetipo: un main en otro módulo se mueve a cli (no se duplica).
    movida = None
    for m in modulos:
        if isinstance(m, dict) and normalize_ident(m.get("nombre")) != "cli":
            fns_m = [f for f in (m.get("funciones") or []) if isinstance(f, dict)]
            mains = [f for f in fns_m if normalize_ident(f.get("nombre")) == "main"]
            if mains and movida is None:
                movida = mains[0]
                m["funciones"] = [f for f in fns_m if f is not movida]
                normalizaciones.append(f"arquetipo cli: main se mueve del módulo {m.get('nombre')} a cli")
    modulos = [m for m in modulos if not (isinstance(m, dict) and isinstance(m.get("funciones"), list) and not m["funciones"])]
    cli = next((m for m in modulos if isinstance(m, dict) and normalize_ident(m.get("nombre")) == "cli"), None)
    if cli is not None and movida is not None:
        cli["funciones"] = [f for f in (cli.get("funciones") or []) if normalize_ident(f.get("nombre")) != "main"] + [movida]
    elif movida is not None:
        cli = {"nombre": "cli", "proposito": "interfaz de línea de órdenes", "funciones": [movida]}
        modulos = [*modulos, cli]
    if cli is None:
        cli = {"nombre": "cli", "proposito": "interfaz de línea de órdenes", "funciones": []}
        modulos = [*modulos, cli]
        normalizaciones.append("arquetipo cli: se añade el módulo cli")
    fns = [f for f in (cli.get("funciones") or []) if isinstance(f, dict)]
    anadidas = _ordenes_del_motor(fns, ordenes, contexto, normalizaciones)  # ADR 0036: las órdenes las decide el motor
    ordenes = [f for f in fns if (normalize_ident(f.get("nombre")) or "").startswith("orden_")]
    main = next((f for f in fns if normalize_ident(f.get("nombre")) == "main"), None)
    anadida = False
    if main is None and len(fns) == 1 and not ordenes:
        main = fns[0]
        normalizaciones.append(f"arquetipo cli: {main.get('nombre')} → main (la interfaz la fija el arquetipo)")
    if main is None:
        main = {"descripcion": "Interpreta la orden recibida en argv, opera sobre los datos y escribe el resultado por la salida estándar."}
        anadida = True
        normalizaciones.append("arquetipo cli: se añade cli.main")
    fns = [f for f in fns if f is not main] + [main]  # main al final del módulo: usa las funciones de las órdenes
    if ordenes:  # ADR 0036: una función por orden; main es el despachador que genera el motor
        for f in ordenes:
            palabra = normalize_ident(f.get("nombre"))[len("orden_"):]
            f.update(nombre=f"orden_{palabra}", firma=f"orden_{palabra}(args: list[str]) -> int", tipo="entrada_salida", formula="",
                     devuelve="código de salida: 0 si la orden va bien y 1 si hay un error")
            if CONTRATO_ARGS not in str(f.get("descripcion") or ""):
                f["descripcion"] = f"{str(f.get('descripcion') or '').strip()} {CONTRATO_ARGS}".strip()
            if len(_efecto_real(str(f.get("efecto") or ""))) < 10:  # el arquetipo conoce el efecto de una orden
                f["efecto"] = "carga y guarda los datos que use y escribe los mensajes por la salida estándar"
        main.update(generada=True, descripcion="Despacha la orden de argv a su función orden_<palabra> (la genera el motor, ADR 0036).",
                    efecto="llama a la función de la orden; si la orden no existe, escribe el mensaje de orden no válida")
        normalizaciones.append(f"arquetipo cli: main es el despachador de {[f['nombre'] for f in ordenes]} (generado por el motor)")
    else:
        descripcion = str(main.get("descripcion") or "").strip()
        if CONTRATO_ARGV not in descripcion:
            descripcion = f"{descripcion} {CONTRATO_ARGV}".strip()
        main["descripcion"] = descripcion
        if not _efecto_real(str(main.get("efecto") or "")):
            main["efecto"] = "lee la orden de argv, carga y guarda los datos que use y escribe los mensajes por la salida estándar"
    main.update(nombre="main", firma=FIRMA_MAIN, tipo="entrada_salida", formula="",
                devuelve="código de salida: 0 si la orden va bien y 1 si hay un error")
    cli["funciones"] = fns
    return modulos, anadidas + (1 if anadida else 0)


def _despachador(ordenes: list[str], mensaje: str) -> str:
    """ADR 0036: main generada por el motor a partir de las funciones de las órdenes."""
    tabla = ", ".join(f"{n[len('orden_'):]!r}: {n}" for n in ordenes)
    return (f'def {FIRMA_MAIN}:\n'
            f'    """Despacha la orden de argv a su función (generada por el motor, ADR 0036)."""\n'
            f'    ordenes = {{{tabla}}}\n'
            f'    if not argv or argv[0] not in ordenes:\n'
            f'        print({mensaje!r})\n'
            f'        return 1\n'
            f'    return ordenes[argv[0]](argv[1:])\n')


def validar_plan(
    ctx: ToolContext, paquete: Any, modulos: Any, reglas: Any = None, descripcion: Any = "", max_funciones: Any = None,
    arquetipo: Any = None, contexto: Any = None, mensaje_orden_no_valida: Any = None, ordenes: Any = None,
) -> dict[str, Any]:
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
    modulos = _fusionar_modulos(modulos, normalizaciones)
    modulos = _deduplicar_funciones(modulos, normalizaciones)
    arquetipo = normalize_ident(arquetipo) if isinstance(arquetipo, str) else None
    arquetipo = arquetipo if arquetipo in ARQUETIPOS else "biblioteca"
    del_motor = 0
    if arquetipo == "cli":
        modulos, del_motor = _aplicar_arquetipo_cli(modulos, normalizaciones, ordenes, str(contexto or ""))
    limite = max_funciones if isinstance(max_funciones, int) and not isinstance(max_funciones, bool) and max_funciones > 0 else None
    if limite is not None and del_motor:
        limite += del_motor  # las funciones que añade el motor no cuentan contra el límite del modelo
    if limite is not None:
        modulos = _fusionar_variantes(modulos, limite, normalizaciones)
    propuestas = [f for m in (modulos if isinstance(modulos, list) else []) if isinstance(m, dict)
                  for f in (m.get("funciones") or []) if isinstance(f, dict)]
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
            otros_nombres = {normalize_ident(f.get("nombre")) for m in modulos if isinstance(m, dict) for f in (m.get("funciones") or []) if isinstance(f, dict)}
            if node.name != nombre and (normalize_ident(node.name) in (nombre, normalize_ident(original)) or normalize_ident(node.name) not in otros_nombres):
                normalizaciones.append(f"{where}.firma: '{node.name}' → '{nombre}'")
                node.name = nombre  # el nombre de la función manda; la firma se ajusta (ADR 0014)
            if node.name != nombre:
                errores.append(f"{where}: la firma define '{node.name}' pero la función se llama '{nombre}'; usa la firma {nombre}(...)")
                continue
            devuelve = str(fn.get("devuelve") or "").strip()  # ADR 0017: contrato de retorno
            retorno = ast.unparse(node.returns) if node.returns is not None else ""
            efecto = str(fn.get("efecto") or "").strip()
            tipo = _tipo_funcion(fn.get("tipo"), efecto)  # ADR 0030: núcleo puro (calculo) o borde (entrada_salida)
            if tipo == "entrada_salida" and normalize_ident(fn.get("tipo")) == "calculo":
                normalizaciones.append(f"{where} ({nombre}): tipo 'calculo' → 'entrada_salida' (declara un efecto: {efecto[:60]})")
            efecto = _efecto_real(efecto)
            if tipo == "entrada_salida" and len(efecto) < 10:
                errores.append(f"{where} ({nombre}): es de entrada_salida y falta 'efecto': qué lee o escribe y dónde; por ejemplo 'escribe el inventario como JSON en el fichero ruta'")
                continue
            if tipo == "calculo" and efecto:
                normalizaciones.append(f"{where} ({nombre}): 'efecto' descartado; las funciones de calculo no leen ni escriben fuera")
                efecto = ""
            if tipo == "entrada_salida" and retorno in {"", "None"} and len(devuelve) < 10:
                devuelve = "nada (None)"
            if len(devuelve) < 10:
                errores.append(f"{where} ({nombre}): falta 'devuelve', qué devuelve y en qué unidades; por ejemplo 'importe del descuento en euros' o 'True si la línea es válida'")
                continue
            if tipo == "calculo" and retorno in _NUMERICOS and not _UNIDADES.search(devuelve):  # ADR 0030: unidades, solo en el núcleo
                errores.append(f"{where} ({nombre}): devuelve {retorno} pero 'devuelve' no indica la unidad o escala ('{devuelve}'); por ejemplo 'importe en euros', 'porcentaje entre 0 y 100' o 'fracción entre 0 y 1'")
                continue
            firma = ast.unparse(node).split("\n")[0].removeprefix("def ").rstrip(":")
            formula = str(fn.get("formula") or "").strip().strip("`")
            if tipo == "entrada_salida" and formula:
                normalizaciones.append(f"{where} ({nombre}): fórmula descartada: las funciones de entrada_salida no tienen fórmula")
                formula = ""
            if "->" in formula or "→" in formula or "=>" in formula:  # 'f(args) -> expr' (formato de los ejemplos): se queda la expresión
                izquierda, derecha = _SEPARADORES.sub(" -> ", formula).rsplit("->", 1)
                if re.match(r"^\s*[^\W\d]\w*\s*\(", izquierda):
                    normalizaciones.append(f"{where} ({nombre}): fórmula '{formula}' → '{derecha.strip()}'")
                    formula = derecha.strip()
            if formula:
                nombres_plan = {normalize_ident(f.get("nombre")) for f in propuestas} - {None}
                formula, _ = normalizar_nombres(formula, nombres_plan)
                motivo = _validar_formula(formula, _arg_names(node), nombres_plan)
                if motivo:
                    normalizaciones.append(f"{where} ({nombre}): fórmula descartada: {motivo}")
                    formula = ""
            funciones.append({
                "modulo": nombre_mod,
                "nombre": nombre,
                "firma": firma,
                "descripcion": str(fn.get("descripcion", "")),
                "tipo": tipo,
                "devuelve": devuelve,
                "efecto": efecto,
                "formula": formula,
                "ejemplos": [str(x) for x in (fn.get("ejemplos") or []) if isinstance(x, (str, int, float))][:3],  # ADR 0023: orientativos
                "generada": bool(fn.get("generada")),  # ADR 0036: la escribe el motor, no el modelo
                "seccion": str(fn.get("seccion") or ""),  # ADR 0040: la parte del contexto que la describe
                "especificacion": seccion_del_contexto(contexto, fn.get("seccion")) if contexto else "",
                "casos": [],
                "archivo": f"{paquete}/{nombre_mod}.py",
                "test_archivo": f"tests/test_{nombre_mod}.py",
                "test_clase": f"Test{_camel(nombre_mod)}",
            })

    for fn, motivo in _verificar_formulas(funciones):  # ADR 0032: la fórmula que contradice sus ejemplos se descarta
        normalizaciones.append(f"{fn['modulo']}.{fn['nombre']}: fórmula descartada: {motivo}")
        fn["formula"] = ""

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
        if rid in vistas_r:
            normalizaciones.append(f"regla '{rid}' repetida: se conserva la primera")
            continue
        if rid in vistos_fn:
            normalizaciones.append(f"regla '{rid}' se llama igual que una función: → 'regla_{rid}'")
            rid = f"regla_{rid}"
            if rid in vistas_r:
                continue
        vistas_r.add(rid)
        reglas_ok.append({"id": rid, "descripcion": str(r.get("descripcion", ""))})

    if limite is not None and len(propuestas) > limite:  # se cuentan todas las propuestas, también las que tienen errores
        nombres = [normalize_ident(f.get("nombre")) or str(f.get("nombre")) for f in propuestas]
        errores.insert(0, f"el sistema debe tener como máximo {limite} función(es) y el plan tiene {len(propuestas)} ({nombres}); "
                          f"agrupa la lógica en {'una sola función' if limite == 1 else str(limite) + ' funciones'}: los casos de error "
                          f"(por ejemplo, un valor negativo) se tratan dentro de la propia función lanzando ValueError")
    ok = not errores
    return {
        "ok": ok,
        "errores": errores,
        "normalizaciones": normalizaciones,
        "paquete": paquete if ok else None,
        "arquetipo": arquetipo,
        # ADR 0036: el texto de orden no válida del contexto (anclado: debe aparecer en él)
        "mensaje_orden_no_valida": (str(mensaje_orden_no_valida).strip().strip("`")
                                    if mensaje_orden_no_valida and str(mensaje_orden_no_valida).strip().strip("`") in str(contexto or "")
                                    else MENSAJE_ORDEN_NO_VALIDA),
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
    if fn.get("efecto"):
        doc += f"\nEfecto: {fn['efecto']}"
    if fn.get("formula"):
        doc += f"\nFórmula: {fn['formula']}"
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
        ordenes = [fn["nombre"] for fn in plan["funciones"] if fn["nombre"].startswith("orden_") and fn["modulo"] == "cli"]
        mensaje = plan.get("mensaje_orden_no_valida") or MENSAJE_ORDEN_NO_VALIDA
        for mod, fns in by_mod.items():
            write(f"{paquete}/{mod}.py", f'"""Módulo {mod}."""\n\n\n' + "\n\n".join(
                _despachador(ordenes, mensaje) if fn.get("generada") else _stub(fn) for fn in fns))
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
        return None, text, f"el código no compila ({_linea_de_error(exc)})"


def _linea_de_error(exc: SyntaxError) -> str:
    """'línea N: mensaje: `código de esa línea`' — como un compilador, para que el reintento sepa qué cambiar."""
    texto = (exc.text or "").strip()
    return f"línea {exc.lineno}: {exc.msg}" + (f": `{texto[:120]}`" if texto else "")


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


_IDENTIFICADOR = re.compile(r"\b[^\W\d]\w*\b")


def normalizar_nombres(codigo: Any, nombres: Any) -> tuple[Any, list[str]]:
    """H018 (ADR 0014): un identificador cuya forma normalizada es un nombre del plan se reescribe con ese nombre.

    calcular_subtotal_línea(1.5, 50) -> calcular_subtotal_linea(1.5, 50)
    """
    validos = {n for n in (nombres or []) if isinstance(n, str)}
    if not isinstance(codigo, str) or not validos:
        return codigo, []
    cambios: dict[str, str] = {}

    def sustituir(m: re.Match[str]) -> str:
        token = m.group(0)
        if token in validos or token.isascii():  # solo nombres con tildes u otros caracteres no ASCII
            return token
        fijo = normalize_ident(token)
        if fijo in validos:
            cambios[token] = fijo
            return fijo
        return token

    nuevo = _IDENTIFICADOR.sub(sustituir, codigo)
    return nuevo, [f"nombre '{a}' → '{b}'" for a, b in cambios.items()]


def insertar_test(ctx: ToolContext, archivo: str, clase: str, funcion: str, codigo: Any, funciones: Any = None) -> dict[str, Any]:
    """Valida uno o varios métodos test_* que usan la función y los inserta en la clase de test."""
    normalizaciones: list[str] = []  # ADR 0029: nombres sin definir (datos.…) los detecta ruff (F821)
    # ADR 0041: el plan normalizó los nombres a ASCII; las referencias con tildes se traducen a ese nombre.
    codigo, cambios_nombres = normalizar_nombres(codigo, [*_plan_por_nombre(funciones), funcion])
    normalizaciones += cambios_nombres
    tree, text, err = _normalize_code(codigo)
    if err:
        return {"ok": False, "error": err}
    text, cambios = normalizar_decimales(text)
    if cambios:
        normalizaciones.append(f"{cambios} assertEqual con decimales → assertAlmostEqual(places=6)")
        tree = ast.parse(text)
    en_codigo, body, envuelto = _bloque_de_tests(tree)
    if envuelto:
        normalizaciones.append("clase envolvente eliminada")
    imports = _imports_estandar(en_codigo)  # ADR 0030/0031: los de la biblioteca estándar van a la cabecera; ruff los valida (ADR 0029)
    descartados = len(en_codigo) - len(imports)
    if descartados:
        normalizaciones.append(f"{descartados} import(s) descartados: no son de la biblioteca estándar (las funciones del plan ya están importadas) o están repetidos")
    lines = text.splitlines(keepends=True)
    metodos: list[ast.FunctionDef] = []
    for node in body:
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
    # Si la llama como atributo (fn.X, datos.X), ruff da el error exacto (F821 Undefined name 'fn'), ADR 0029.
    if not any((isinstance(n, ast.Name) and n.id == funcion) or (isinstance(n, ast.Attribute) and n.attr == funcion)
               for m in metodos for n in ast.walk(m)):
        return {"ok": False, "error": f"los tests deben llamar a {funcion}(...)"}
    if not any(isinstance(n, ast.Attribute) and n.attr.startswith("assert") for m in metodos for n in ast.walk(m)):
        return {"ok": False, "error": "los tests deben usar self.assert... para comprobar resultados"}
    existentes = {b.path for b in parse_blocks(ctx.read_text(archivo), archivo)}
    for m in metodos:
        if f"{clase}.{m.name}" in existentes:
            return {"ok": False, "error": f"ya existe un test llamado {m.name}; usa otro nombre (por ejemplo test_{funcion}_casos)"}
    source = "\n\n".join(textwrap.dedent("".join(lines[_start(m) - 1 : m.end_lineno])) for m in metodos)
    previo = ctx.read_text(archivo)
    if imports:
        imp = ensure_imports(ctx, archivo, imports)
        if not imp["ok"]:
            return {"ok": False, "error": imp["error"]}
    res = insert_block(ctx, archivo, source, parent=clase)
    if not res.get("ok"):
        ctx.safe_path(archivo).write_text(previo, encoding="utf-8")  # sin los imports de un intento rechazado
    res["imports"] = imports
    res["metodos"] = [m.name for m in metodos]
    res["normalizaciones"] = normalizaciones
    return res


def _bloque_de_tests(tree: ast.Module) -> tuple[list[ast.stmt], list[ast.stmt], bool]:
    """ADR 0031: un bloque de tests en formato natural (un módulo de tests estándar: imports, los métodos sueltos o
    dentro de una clase TestCase y el `if __name__ == "__main__"` final). Devuelve (imports, métodos, venía en clase).
    Lo usan la inserción y la corrección de tests: un solo contrato."""
    nodos = [n for n in tree.body if not _es_main(n)]  # el fichero de tests ya tiene su main
    imports = [n for n in nodos if isinstance(n, (ast.Import, ast.ImportFrom))]
    resto = [n for n in nodos if not isinstance(n, (ast.Import, ast.ImportFrom))]
    if len(resto) == 1 and isinstance(resto[0], ast.ClassDef):
        return imports, resto[0].body, True
    return imports, resto, False


def _es_main(nodo: ast.stmt) -> bool:
    """`if __name__ == "__main__": ...`"""
    return isinstance(nodo, ast.If) and "__name__" in ast.unparse(nodo.test) and "__main__" in ast.unparse(nodo.test)


def _imports_estandar(body: list[ast.stmt]) -> list[str]:
    """Líneas de import de la biblioteca estándar (sin unittest, que ya está en la cabecera)."""
    lineas: list[str] = []
    for n in body:
        if isinstance(n, ast.Import):
            nombres = [a for a in n.names if a.name.split(".")[0] in sys.stdlib_module_names and a.name != "unittest"]
            lineas += [ast.unparse(ast.Import(names=[a])) for a in nombres]
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and (n.module or "").split(".")[0] in sys.stdlib_module_names:
            lineas.append(ast.unparse(n))
    return list(dict.fromkeys(lineas))


def _start(node: ast.AST) -> int:
    decos = getattr(node, "decorator_list", None) or []
    return min([d.lineno for d in decos] + [node.lineno])


def _numeros(nodo: Any) -> set[float]:
    """Números literales (no booleanos) contenidos en un valor o nodo AST, recorriendo listas y diccionarios."""
    if isinstance(nodo, ast.AST):
        return {float(n.value) for n in ast.walk(nodo) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)}
    if isinstance(nodo, bool):
        return set()
    if isinstance(nodo, (int, float)):
        return {float(nodo)}
    if isinstance(nodo, (list, tuple, set)):
        return set().union(*(_numeros(x) for x in nodo)) if nodo else set()
    if isinstance(nodo, dict):
        return _numeros(list(nodo.values()))
    return set()


def _formula_usa_argumentos(ejemplo: str, caso: dict[str, Any]) -> str | None:
    """ADR 0022: una fórmula debe usar algún número de la llamada (evita copiar fórmulas de otras funciones)."""
    if "formula" not in caso:
        return None
    call = ast.parse(caso["llamada"], mode="eval").body
    argumentos = _numeros([ast.literal_eval(a) for a in [*call.args, *(k.value for k in call.keywords)]])  # type: ignore[union-attr]
    if not argumentos - {0.0}:
        return None
    if _numeros(ast.parse(caso["formula"], mode="eval")) & argumentos:
        return None
    return (f"en '{ejemplo}' la fórmula no usa ningún número de la llamada {caso['llamada']}; "
            f"calcula el resultado a partir de esos argumentos y de las reglas del contexto")


def _exigir_formula(ejemplo: str, caso: dict[str, Any]) -> str | None:
    """ADR 0022: un resultado decimal escrito a mano se rechaza, salvo 0 o un valor igual a un argumento."""
    esperado = caso.get("esperado")
    if "formula" in caso or "excepcion" in caso or isinstance(esperado, bool) or not isinstance(esperado, (int, float)):
        return None
    if esperado == 0:
        return None
    call = ast.parse(caso["llamada"], mode="eval").body
    argumentos = [ast.literal_eval(a) for a in [*call.args, *(k.value for k in call.keywords)]]  # type: ignore[union-attr]
    if any(isinstance(a, (int, float)) and not isinstance(a, bool) and a == esperado for a in argumentos):
        return None
    llamada = caso["llamada"]
    return (f"en '{ejemplo}' el resultado {esperado!r} es un número escrito a mano; escribe la fórmula con los números "
            f"de la llamada para que el sistema la calcule (por ejemplo, area_rectangulo(3.0, 4.0) -> 3.0 * 4.0)")


def validar_ejemplos(ctx: ToolContext, fn: Any, ejemplos: Any) -> dict[str, Any]:
    """ADR 0021: analiza los ejemplos de una función y calcula sus fórmulas. ok si hay al menos uno válido."""
    if not isinstance(fn, dict):
        return {"ok": False, "error": "falta la función", "casos": []}
    node, err = _parse_signature(str(fn.get("firma", "")))
    if err or node is None:
        return {"ok": False, "error": err, "casos": []}
    node.name = fn["nombre"]
    casos: list[dict[str, Any]] = []
    descartados: list[str] = []
    decimal = node.returns is not None and ast.unparse(node.returns) in {"float", "Decimal", "decimal.Decimal"}
    for ejemplo in ejemplos if isinstance(ejemplos, list) else []:
        caso, error = parse_ejemplo(ejemplo, fn["nombre"], node)
        if not error and decimal:
            error = _exigir_formula(ejemplo, caso)
        if not error:
            error = _formula_usa_argumentos(ejemplo, caso)
        if error:
            descartados.append(error)
        elif caso not in casos:
            casos.append(caso)
    if not casos:
        detalle = "; ".join(descartados[:3]) or "no se recibió ningún ejemplo"
        return {"ok": False, "error": f"ningún ejemplo válido: {detalle}", "casos": [], "descartados": descartados}
    return {"ok": True, "error": None, "casos": casos, "descartados": descartados}


def tests_desde_ejemplos(ctx: ToolContext, fn: Any, casos: Any = None) -> dict[str, Any]:
    """ADR 0019/0021: un test por ejemplo validado, sin LLM."""
    casos = casos if isinstance(casos, list) and casos else (fn.get("casos") if isinstance(fn, dict) else None)
    if not isinstance(fn, dict) or not casos:
        return {"ok": False, "error": "la función no tiene ejemplos válidos", "metodos": []}
    metodos: list[str] = []
    for i, caso in enumerate(casos, start=1):
        cabecera = f"def test_{fn['nombre']}_ejemplo_{i}(self):\n"
        if "excepcion" in caso:
            cuerpo = f"    with self.assertRaises({caso['excepcion']}):\n        {caso['llamada']}\n"
        elif isinstance(caso["esperado"], float):
            places = 2 if "formula" in caso else 6  # ADR 0020: las fórmulas no redondean, las implementaciones sí
            cuerpo = f"    self.assertAlmostEqual({caso['llamada']}, {caso['esperado']!r}, places={places})\n"
        else:
            cuerpo = f"    self.assertEqual({caso['llamada']}, {caso['esperado']!r})\n"
        if "formula" in caso:
            cuerpo = f"    # {caso['esperado']!r} = {caso['formula']}\n" + cuerpo
        metodos.append(cabecera + cuerpo)
    res = insert_block(ctx, fn["test_archivo"], "\n\n".join(metodos), parent=fn["test_clase"])
    res["metodos"] = [f"test_{fn['nombre']}_ejemplo_{i}" for i in range(1, len(metodos) + 1)]
    res["formulas"] = [c["formula"] for c in casos if "formula" in c]
    return res


_TEST_DEL_PLAN = re.compile(r"(_ejemplo_\d+|^test_escenario_\d+)$")  # protegidos: ejemplos del plan (ADR 0019) y escenarios (ADR 0033)


# --- Implementación y corrección -----------------------------------------------------------


def _modulo(fn: dict[str, Any]) -> str:
    return fn["archivo"].removesuffix(".py").replace("/", ".")


def _plan_por_nombre(funciones: Any) -> dict[str, dict[str, Any]]:
    return {f["nombre"]: f for f in funciones if isinstance(f, dict) and "nombre" in f} if isinstance(funciones, list) else {}


def catalogo(funciones: Any, excluir: str | None = None) -> list[str]:
    """ADR 0018: una línea por función del plan con su import, firma y contrato de retorno."""
    return [
        f"from {_modulo(f)} import {nombre}  # {f.get('firma', nombre)} — {f.get('devuelve', '')}".rstrip(" —")
        for nombre, f in _plan_por_nombre(funciones).items() if nombre != excluir
    ]


def contexto_funcion(ctx: ToolContext, fn: Any, funciones: Any = None) -> dict[str, Any]:
    """Contexto mínimo para implementar una función: su stub, sus tests, las firmas del módulo y el catálogo del sistema."""
    if not isinstance(fn, dict):
        return {"ok": False, "error": "falta la función"}
    stub = read_block(ctx, fn["archivo"], fn["nombre"])
    if not stub.get("found"):
        return {"ok": False, "error": stub.get("error")}
    test_text = ctx.read_text(fn["test_archivo"]) if ctx.safe_path(fn["test_archivo"]).is_file() else ""
    pattern = re.compile(rf"\b{re.escape(fn['nombre'])}\b")
    tests = [b.content for b in parse_blocks(test_text, fn["test_archivo"]) if b.kind == "method" and pattern.search(b.content)]
    # ADR 0033: los tests de aceptación (escenarios del usuario) que ejercitan la función también guían su implementación:
    # contienen la especificación exacta de la interfaz (órdenes y mensajes) copiada del contexto.
    if ctx.safe_path(ARCHIVO_ESCENARIOS).is_file():
        if fn["nombre"].startswith("orden_"):  # ADR 0036: la función de una orden ve los escenarios que la ejecutan
            pattern = re.compile(rf"\[{re.escape(fn['nombre'])}\]")
        tests += [b.content for b in parse_blocks(ctx.read_text(ARCHIVO_ESCENARIOS), ARCHIVO_ESCENARIOS)
                  if b.kind == "method" and b.path.split(".")[-1].startswith("test_escenario_") and pattern.search(b.content)]
    otras = [b.signature for b in parse_blocks(ctx.read_text(fn["archivo"]), fn["archivo"]) if b.kind == "function" and b.path != fn["nombre"]]
    return {"ok": True, "stub": stub["content"], "hash": stub["hash"], "tests": tests, "otras_funciones": otras,
            "catalogo": catalogo(funciones, excluir=fn["nombre"]), "especificacion": fn.get("especificacion", "")}


def _sin_imports_del_plan(text: str, tree: ast.Module, nombres_plan: set[str]) -> tuple[str, ast.Module]:
    """Quita de los import que escribe el modelo (arriba o dentro de la función) los nombres de funciones del plan; el
    motor añade después el import correcto de las que se llaman. Los demás nombres de cada import se conservan."""
    lines = text.splitlines(keepends=True)
    cambios: list[tuple[int, int, str]] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and any(a.name in nombres_plan for a in n.names):
            restantes = [a for a in n.names if a.name not in nombres_plan]
            sangria = lines[n.lineno - 1][: len(lines[n.lineno - 1]) - len(lines[n.lineno - 1].lstrip())]
            nueva = f"{sangria}{ast.unparse(ast.ImportFrom(module=n.module, names=restantes, level=n.level))}\n" if restantes else ""
            cambios.append((n.lineno, n.end_lineno or n.lineno, nueva))
    if not cambios:
        return text, tree
    for inicio, fin, nueva in sorted(cambios, reverse=True):
        lines[inicio - 1 : fin] = [nueva] if nueva else []
    nuevo = "".join(lines)
    try:
        return nuevo, ast.parse(nuevo)
    except SyntaxError:  # p. ej. el import era la única sentencia de un bloque: se deja como estaba
        return text, tree


def _es_clase_de_test(nodo: ast.stmt) -> bool:
    return isinstance(nodo, ast.ClassDef) and (nodo.name.startswith("Test") or any("TestCase" in ast.unparse(b) for b in nodo.bases))


def _extraer_funcion(text: str, tree: ast.Module, nombre: str, plan: dict[str, dict[str, Any]], notas: list[str]) -> tuple[str, ast.Module]:
    """ADR 0041: del módulo que devuelve el modelo se queda la función pedida. Se descartan sus tests (clases de test y
    `if __name__ == "__main__"`) y las copias de funciones del plan; las funciones auxiliares nuevas pasan a estar
    definidas dentro de la función. Cada descarte queda en las notas."""
    cuerpo: list[ast.stmt] = []
    for n in tree.body:
        if _es_clase_de_test(n):
            notas.append(f"clase de test {n.name} descartada (los tests ya están en su fichero)")
        elif _es_main(n):
            notas.append("bloque if __name__ == '__main__' descartado")
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name != nombre and n.name in plan:
            notas.append(f"copia de {n.name} descartada (está en {_modulo(plan[n.name])}; el import se añade solo)")
        else:
            cuerpo.append(n)
    objetivo = next((n for n in cuerpo if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nombre), None)
    auxiliares = [n for n in cuerpo if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n is not objetivo]
    if objetivo is None or (len(cuerpo) == len(tree.body) and not auxiliares):
        return text, tree
    lineas = text.splitlines(keepends=True)
    propia = lineas[_start(objetivo) - 1 : objetivo.end_lineno]
    if auxiliares:  # dentro de la función, tras el docstring: no tocan el resto del módulo
        sentencias = objetivo.body[1:] if (objetivo.body and isinstance(objetivo.body[0], ast.Expr)
                                           and isinstance(getattr(objetivo.body[0], "value", None), ast.Constant)) else objetivo.body
        ancla = sentencias[0] if sentencias else objetivo.body[-1]
        posicion = (ancla.lineno - _start(objetivo)) if sentencias else len(propia)
        sangria = " " * (ancla.col_offset if sentencias else objetivo.col_offset + 4)
        insertadas: list[str] = []
        for aux in auxiliares:
            fuente = textwrap.dedent("".join(lineas[_start(aux) - 1 : aux.end_lineno]))
            insertadas += [(sangria + l) if l.strip() else "\n" for l in fuente.splitlines(keepends=True)]
            notas.append(f"función auxiliar {aux.name} definida dentro de {nombre}")
        propia = propia[:posicion] + insertadas + propia[posicion:]
    resto = [n for n in cuerpo if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    cabecera = "".join("".join(lineas[_start(n) - 1 : n.end_lineno]) for n in resto)
    nuevo = cabecera + "".join(propia)
    try:
        return nuevo, ast.parse(textwrap.dedent(nuevo))
    except SyntaxError:
        return text, tree


_PALABRAS_FICHERO = re.compile(r"\b(fichero|archivo|json|ruta|disco)\b", re.I)


def _borde_duplicado(nodo: ast.FunctionDef | ast.AsyncFunctionDef, nombre: str, plan: dict[str, dict[str, Any]]) -> str | None:
    """ADR 0030: si el plan tiene funciones dedicadas a leer o escribir ficheros, ninguna otra abre ficheros por su cuenta:
    las llama. Devuelve el error con las funciones que debe usar, o None."""
    bordes = [f for n, f in plan.items() if n != nombre and f.get("tipo") == "entrada_salida"
              and _PALABRAS_FICHERO.search(str(f.get("efecto") or ""))]
    if not bordes or (plan.get(nombre) or {}).get("modulo") in {f.get("modulo") for f in bordes}:
        return None
    abre = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open" for n in ast.walk(nodo))
    if not abre:
        return None
    usar = ", ".join(f"{f['nombre']}(...)" for f in bordes)
    return (f"{nombre} abre ficheros por su cuenta, pero el sistema ya tiene funciones para eso: usa {usar} "
            f"(se importan solas) en lugar de open()")


def _check_function(
    codigo: Any, nombre: str, arg_names: list[str] | None,
    plan: dict[str, dict[str, Any]] | None = None, archivo: str | None = None, notas: list[str] | None = None,
) -> tuple[str | None, str, list[str]]:
    """Valida que el código define la función 'nombre'. Devuelve (error, código_función, imports).

    Con el plan (ADR 0018): rechaza redefiniciones de funciones del sistema y añade los imports de las
    funciones del plan que llama y están en otro módulo.
    """
    codigo, cambios_nombres = normalizar_nombres(codigo, [*(plan or {}), nombre])  # ADR 0041: nombres del plan con tildes
    if notas is not None:
        notas += cambios_nombres
    tree, text, err = _normalize_code(codigo)
    if err:
        return err, "", []
    if plan:  # ADR 0034: los imports de funciones del plan los decide el motor (sabe dónde está cada una)
        text, tree = _sin_imports_del_plan(text, tree, set(plan))
    text, tree = _extraer_funcion(text, tree, nombre, plan or {}, notas if notas is not None else [])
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
    cuerpo = node.body[1:] if node.body and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant) else node.body
    lineas_codigo = (node.end_lineno or 0) - cuerpo[0].lineno + 1 if cuerpo else 0
    if lineas_codigo > MAX_LINEAS_FUNCION:  # ADR 0039: funciones pequeñas
        return (f"la función {nombre} tiene {lineas_codigo} líneas de código (máximo {MAX_LINEAS_FUNCION}): hazla más corta "
                f"usando las funciones del sistema y quitando lo que la especificación no pide"), "", []
    if arg_names is not None and _arg_names(node) != arg_names:
        return f"la función debe mantener los parámetros {arg_names}; tiene {_arg_names(node)}", "", []
    if any(isinstance(n, ast.Raise) and n.exc is not None and "NotImplementedError" in ast.unparse(n.exc) for n in ast.walk(node)):
        return "la función sigue lanzando NotImplementedError; impleméntala", "", []
    if plan and (err_borde := _borde_duplicado(node, nombre, plan)):  # ADR 0030: los bordes son finos y el resto delega en ellos
        return err_borde, "", []
    if plan:
        for n in ast.walk(node):
            if n is not node and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in plan:
                return (f"no redefinas {n.name} dentro de {nombre}: ya existe en {_modulo(plan[n.name])}; "
                        f"llámala directamente ({n.name}(...)), el import se añade solo"), "", []
        locales = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        locales |= set(_arg_names(node))
        llamadas = {n.func.id for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        for nombre_llamado in sorted(llamadas & set(plan)):
            destino = plan[nombre_llamado]
            if nombre_llamado != nombre and nombre_llamado not in locales and destino["archivo"] != archivo:
                imports.append(f"from {_modulo(destino)} import {nombre_llamado}")
    return None, "".join(lines[_start(node) - 1 : node.end_lineno]), imports


def _limpiar_imports(ctx: ToolContext, archivo: str, lineas: list[Any]) -> list[str]:
    """ADR 0014: quita comentarios, imports del propio módulo (circulares) y nombres que el fichero ya define o importa."""
    propio = archivo.removesuffix(".py").replace("/", ".")
    try:
        existentes = ast.parse(ctx.read_text(archivo))
    except (SyntaxError, ToolError):
        existentes = ast.Module(body=[], type_ignores=[])
    ya: set[str] = set()
    for n in existentes.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            ya |= {(a.asname or a.name).split(".")[0] for a in n.names}
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            ya.add(n.name)
    limpias: list[str] = []
    for linea in lineas:
        if not isinstance(linea, str):
            continue
        texto = linea.split("#", 1)[0].strip()
        try:
            nodo = ast.parse(texto).body[0] if texto else None
        except SyntaxError:
            nodo = None
        if not isinstance(nodo, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(nodo, ast.ImportFrom) and nodo.module == propio:
            continue  # importarse a sí mismo provoca un import circular
        nombres = [a for a in nodo.names if (a.asname or a.name).split(".")[0] not in ya]
        if not nombres:
            continue
        nodo.names = nombres
        texto = ast.unparse(nodo)
        if texto not in limpias:
            limpias.append(texto)
            ya |= {(a.asname or a.name).split(".")[0] for a in nombres}
    return limpias


def _insertar_imports_locales(source: str, lineas: list[str]) -> str:
    """Inserta imports al principio del cuerpo de la función (tras el docstring), con su sangría."""
    if not lineas:
        return source
    texto = textwrap.dedent(source)
    node = ast.parse(texto).body[0]
    cuerpo = node.body  # type: ignore[attr-defined]
    primero = cuerpo[1] if len(cuerpo) > 1 and isinstance(cuerpo[0], ast.Expr) and isinstance(getattr(cuerpo[0], "value", None), ast.Constant) and isinstance(cuerpo[0].value.value, str) else cuerpo[0]
    filas = texto.splitlines(keepends=True)
    sangria = " " * primero.col_offset
    ya = {l.strip() for l in filas}
    nuevas = [f"{sangria}{l}\n" for l in lineas if l not in ya]
    inicio = min([d.lineno for d in getattr(primero, "decorator_list", [])] + [primero.lineno])
    return "".join(filas[: inicio - 1] + nuevas + filas[inicio - 1 :])


def _preparar_imports(ctx: ToolContext, archivo: str, source: str, lineas: list[Any], plan: dict[str, dict[str, Any]]) -> tuple[str, list[str], list[str]]:
    """Separa los imports propuestos: los de funciones del plan de otros módulos van dentro de la función (regla de diseño:
    así no pueden formar ciclos); el resto, al principio del módulo. Los no usados o imposibles los detectan ruff (F401)
    y la comprobación de importación (ADR 0029). Devuelve (source, globales, locales)."""
    modulos_plan = {_modulo(f) for f in plan.values()}
    globales: list[str] = []
    locales: list[str] = []
    for linea in _limpiar_imports(ctx, archivo, lineas):
        nodo = ast.parse(linea).body[0]
        (locales if isinstance(nodo, ast.ImportFrom) and nodo.module in modulos_plan else globales).append(linea)
    return _insertar_imports_locales(source, locales), globales, locales


def implementar_funcion(
    ctx: ToolContext, archivo: str, funcion: str, codigo: Any, imports: Any = None,
    expected_hash: str | None = None, funciones: Any = None,
) -> dict[str, Any]:
    """Sustituye el stub por la implementación, si mantiene nombre y parámetros y compila."""
    stub = read_block(ctx, archivo, funcion)
    if not stub.get("found"):
        return {"ok": False, "error": stub.get("error")}
    stub_node = ast.parse(textwrap.dedent(stub["content"])).body[0]
    normalizaciones: list[str] = []
    err, source, extra_imports = _check_function(codigo, funcion, _arg_names(stub_node), _plan_por_nombre(funciones), archivo, normalizaciones)  # type: ignore[arg-type]
    if err:
        return {"ok": False, "error": err}
    source, lines, _ = _preparar_imports(ctx, archivo, source, (list(imports) if isinstance(imports, list) else []) + extra_imports, _plan_por_nombre(funciones))
    previo = ctx.read_text(archivo)
    if lines:
        imp = ensure_imports(ctx, archivo, lines)
        if not imp["ok"]:
            return {"ok": False, "error": f"imports: {imp['error']}"}
    # Añadir imports mueve las líneas del bloque pero no su contenido: el hash esperado sigue valiendo.
    res = replace_block(ctx, archivo, funcion, source, expected_hash=expected_hash)
    if not res["ok"]:
        write_file(ctx, archivo, previo, overwrite=True)  # la edición no se aplica: tampoco sus imports
    res["archivo"] = archivo
    res["normalizaciones"] = normalizaciones
    return res


def _pasan(pruebas: dict[str, Any]) -> set[str]:
    return set(pruebas.get("tests", [])) - {f["test"] for f in pruebas.get("fallos", [])}


def implementar_mejor(
    ctx: ToolContext, archivo: str, funcion: str, candidatos: Any = None, codigo: Any = None,
    expected_hash: str | None = None, funciones: Any = None,
) -> dict[str, Any]:
    """ADR 0038: prueba cada implementación candidata, ejecuta los tests y se queda con la que más tests pasa."""
    codigos = [c.get("codigo") for c in candidatos if isinstance(c, dict)] if isinstance(candidatos, list) and candidatos else [codigo]
    previo = ctx.read_text(archivo)
    mejor: tuple[int, int, str, dict[str, Any]] | None = None
    primero_fallido: dict[str, Any] | None = None
    for i, cod in enumerate(codigos):
        ctx.safe_path(archivo).write_text(previo, encoding="utf-8")
        res = implementar_funcion(ctx, archivo, funcion, cod, expected_hash=expected_hash, funciones=funciones)
        if not res.get("ok"):
            primero_fallido = primero_fallido or res
            continue
        pasan = run_tests(ctx)["pasan"] if len(codigos) > 1 else 0
        if mejor is None or pasan > mejor[0]:
            mejor = (pasan, i, ctx.read_text(archivo), res)
    if mejor is None:
        ctx.safe_path(archivo).write_text(previo, encoding="utf-8")
        return primero_fallido or {"ok": False, "error": "no hay ninguna implementación candidata"}
    ctx.safe_path(archivo).write_text(mejor[2], encoding="utf-8")
    return {**mejor[3], "candidatos": len(codigos), "elegido": mejor[1] + 1, "tests_en_verde": mejor[0]}


def aplicar_mejor_correccion(
    ctx: ToolContext, info: Any, candidatos: Any = None, funciones: Any = None, obligado: Any = None,
    vuelta: Any = None, antes: Any = None, objetivo: Any = None, etiqueta: Any = None,
) -> dict[str, Any]:
    """ADR 0038: aplica cada corrección candidata, ejecuta los tests y se queda con la mejor: sin regresiones, que arregle
    el test que falla y con más tests en verde. Las demás se deshacen."""
    opciones = [c for c in candidatos if isinstance(c, dict)] if isinstance(candidatos, list) else []
    if not opciones or not isinstance(info, dict):
        return aplicar_correccion(ctx, info, objetivo, None, funciones=funciones, obligado=obligado, etiqueta=etiqueta, vuelta=vuelta)
    archivos = [a for a in {info.get("impl_archivo"), info.get("test_archivo")} if a and ctx.safe_path(a).is_file()]
    foto = {a: ctx.read_text(a) for a in archivos}
    pasaban = _pasan(antes) if isinstance(antes, dict) else set()
    mejor: tuple[tuple[int, int, int], dict[str, str], dict[str, Any]] | None = None
    primero_fallido: dict[str, Any] | None = None
    for c in opciones:
        for a, texto in foto.items():
            ctx.safe_path(a).write_text(texto, encoding="utf-8")
        res = aplicar_correccion(ctx, info, objetivo or c.get("objetivo"), c.get("codigo"), funciones=funciones, obligado=obligado,
                                 etiqueta=etiqueta, vuelta=vuelta)
        res["explicacion"] = c.get("explicacion", "")
        if not res.get("ok"):
            primero_fallido = primero_fallido or res
            continue
        despues = run_tests(ctx)
        verdes = _pasan(despues)
        puntos = (0 if pasaban - verdes else 1, 1 if info.get("test") in verdes else 0, len(verdes))
        if mejor is None or puntos > mejor[0]:
            mejor = (puntos, {a: ctx.read_text(a) for a in archivos}, res)
    if mejor is None:
        for a, texto in foto.items():
            ctx.safe_path(a).write_text(texto, encoding="utf-8")
        return primero_fallido or {"ok": False, "error": "no hay ninguna corrección candidata", "test": info.get("test"), "vuelta": vuelta}
    for a, texto in mejor[1].items():
        ctx.safe_path(a).write_text(texto, encoding="utf-8")
    return {**mejor[2], "candidatos": len(opciones)}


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
    plan = _plan_por_nombre(fns)
    if impl_bloque and plan.get(str(impl_bloque).split(".")[-1], {}).get("generada"):
        # ADR 0036: la función generada por el motor (el despachador) no se corrige: el fallo va a la función de su orden
        m = re.search(r"\[(orden_\w+)\]", info["mensaje"]) or re.search(r"\b(orden_\w+)\b", str(info.get("linea_impl_que_falla") or ""))
        impl_archivo, impl_bloque = (plan[m.group(1)]["archivo"], m.group(1)) if m and m.group(1) in plan else (None, None)
    if impl_archivo and impl_bloque:
        ib = read_block(ctx, impl_archivo, impl_bloque)
        if ib.get("found") and ib["kind"] not in {"function", "method"}:
            # p. ej. un error en la línea de imports: la función a corregir es la que llama el test
            ib = {"found": False}
            for fn in fns:
                if re.search(rf"\b{re.escape(fn['nombre'])}\s*\(", test_code):
                    impl_archivo, ib = fn["archivo"], read_block(ctx, fn["archivo"], fn["nombre"])
                    break
        if ib.get("found"):
            info.update(impl_archivo=impl_archivo, impl_bloque=ib["path"], impl_codigo=ib["content"], impl_hash=ib["hash"])
            fn = next((f for f in fns if f["nombre"] == ib["path"].split(".")[-1]), None)
            if fn:
                info.update(descripcion=fn["descripcion"], devuelve=fn.get("devuelve", ""), efecto=fn.get("efecto", ""), formula=fn.get("formula", ""), ejemplos=fn["ejemplos"],
                            especificacion=fn.get("especificacion", ""))
    info["catalogo"] = catalogo(fns, excluir=(info.get("impl_bloque") or "").split(".")[-1] or None)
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


MAX_LINEAS_FUNCION = 40  # ADR 0039: sin contar el docstring
PRESUPUESTO_TEST = 5  # ADR 0037: cubre la secuencia impl, impl, reimplementar, test, test (ADR 0027) antes de la cuarentena


def _protegido(test: Any) -> bool:
    return bool(_TEST_DEL_PLAN.search(str(test or "").split(".")[-1]))


def registrar_intento(ctx: ToolContext, intentos: Any, cambio: Any) -> dict[str, Any]:
    """ADR 0037: cuenta los intentos de corrección por test (aplicados o rechazados). Un rechazo con el mismo motivo que
    el anterior para el mismo test cuenta doble: es un intento sin progreso."""
    actual = dict(intentos) if isinstance(intentos, dict) else {}
    if not isinstance(cambio, dict) or not cambio.get("test") or cambio.get("vuelta") in (None, actual.get("__vuelta__")):
        return actual
    test = str(cambio["test"])
    errores = dict(actual.get("__errores__") or {})
    repetido = not cambio.get("ok") and cambio.get("error") and errores.get(test) == cambio.get("error")
    actual[test] = int(actual.get(test, 0)) + (2 if repetido else 1)
    errores[test] = None if cambio.get("ok") else cambio.get("error")
    actual.update(__vuelta__=cambio.get("vuelta"), __errores__=errores)
    return actual


def tests_en_cuarentena(ctx: ToolContext, pruebas: Any, intentos: Any) -> list[str]:
    """ADR 0037: tests escritos por el modelo que siguen fallando tras agotar su presupuesto. Los protegidos, nunca."""
    cuenta = intentos if isinstance(intentos, dict) else {}
    fallos = pruebas.get("fallos", []) if isinstance(pruebas, dict) else []
    return sorted({f["test"] for f in fallos if not _protegido(f["test"]) and int(cuenta.get(f["test"], 0)) >= PRESUPUESTO_TEST})


def elegir_fallo(ctx: ToolContext, pruebas: Any, historial: Any = None, funciones: Any = None, intentos: Any = None) -> dict[str, Any] | None:
    """Agrupa los fallos por función probada y elige el grupo menos intentado y más numeroso (ADR 0015). ADR 0037: los
    tests protegidos van primero y los que están en cuarentena salen de la rotación."""
    fallos = pruebas.get("fallos", []) if isinstance(pruebas, dict) else []
    cuarentena = set(tests_en_cuarentena(ctx, pruebas, intentos))
    fallos = [f for f in fallos if f["test"] not in cuarentena]
    protegidos = [f for f in fallos if _protegido(f["test"])]
    fallos = protegidos or fallos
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


def objetivo_obligado(ctx: ToolContext, descartados: Any, test: Any) -> str:
    """H021 (peldaño 3, ADR 0027): secuencia por test atascado:
    2 correcciones de la implementación sin efecto -> 'reimplementar' (una vez) -> 'test';
    2 correcciones del test sin efecto -> 'implementacion'."""
    if not isinstance(test, str):
        return "cualquiera"
    protegido = bool(_TEST_DEL_PLAN.search(test.split(".")[-1]))  # ADR 0033: un test protegido nunca se corrige
    lista = [d for d in descartados if isinstance(d, str)] if isinstance(descartados, list) else []
    def fallidas(objetivo: str) -> int:
        return sum(1 for d in lista if d.startswith(f"{objetivo} en ") and f"no arregló {test} " in d)
    impl, reimpl, tests = fallidas("implementacion"), fallidas("reimplementacion"), fallidas("test")
    if impl >= 2 and reimpl == 0:
        return "reimplementar"
    if protegido:  # ADR 0035: el motor sabe que el test no se puede tocar; desde el primer intento
        return "implementacion"
    if impl >= 2 and tests < 2:
        return "test"
    if tests >= 2 and impl < 2:
        return "implementacion"
    return "cualquiera"


def stub_funcion(ctx: ToolContext, funciones: Any, nombre: Any) -> str | None:
    """ADR 0027: el stub de una función del plan (firma, descripción, contrato y ejemplos), sin implementación."""
    fn = _plan_por_nombre(funciones).get(str(nombre or "").split(".")[-1])
    return _stub(fn) if fn else None


_MARCA_BUSCAR = "<<<<<<< BUSCAR"
_EDICION = re.compile(r"<<<<<<<\s*BUSCAR[^\n]*\n(.*?)\n?=======[^\n]*\n(.*?)\n?>>>>>>>\s*REEMPLAZAR", re.S)


def _ambiguo(texto: str, buscar: str) -> str:
    """Error de BUSCAR ambiguo con cada aparición y la línea que la precede, para que el modelo elija cuál cambiar."""
    lineas = texto.split("\n")
    primera = buscar.strip().splitlines()[0].strip()
    sitios = [i for i, l in enumerate(lineas) if l.strip() == primera]
    detalle = "; ".join(f"línea {i + 1}, después de `{lineas[i - 1].strip()[:70]}`" for i in sitios[:4] if i > 0)
    return (f"el texto de BUSCAR ('{primera[:80]}') aparece {len(sitios)} veces ({detalle}): "
            f"añade a BUSCAR la línea anterior para indicar cuál cambias")


def _objetivo_por_contenido(info: dict[str, Any], codigo: Any) -> str | None:
    """ADR 0041: 'implementacion' o 'test' según lo que contiene el código, o None si no se puede saber."""
    if not isinstance(codigo, str) or not codigo.strip():
        return None
    texto = strip_code_fences(codigo)
    bloques = {"implementacion": info.get("impl_codigo") or "", "test": info.get("test_codigo") or ""}
    if _MARCA_BUSCAR in texto:  # las ediciones van al bloque donde está su texto BUSCAR
        ediciones = _EDICION.findall(texto)
        donde = [b for b, base in bloques.items() if base and ediciones and all(aplicar_ediciones(base, f"<<<<<<< BUSCAR\n{x}\n=======\n{y}\n>>>>>>> REEMPLAZAR")[1] is None
                                                                               for x, y in ediciones)]
        return donde[0] if len(donde) == 1 else None
    try:
        tree = ast.parse(textwrap.dedent(texto))
    except SyntaxError:
        return None
    definidos = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    impl = str(info.get("impl_bloque") or "").split(".")[-1]
    test = str(info.get("test_bloque") or "").split(".")[-1]
    es_impl, es_test = bool(impl) and impl in definidos, bool(test) and test in definidos
    return "implementacion" if es_impl and not es_test else "test" if es_test and not es_impl else None


def aplicar_ediciones(original: str, ediciones: str) -> tuple[str, str | None]:
    """ADR 0035: aplica ediciones BUSCAR/REEMPLAZAR sobre un bloque. El texto buscado debe aparecer una sola vez, exacto
    o con otra sangría (en ese caso el reemplazo se re-sangra igual). Devuelve (texto nuevo, error)."""
    bloques = _EDICION.findall(ediciones)
    if not bloques:
        return original, "no hay ninguna edición completa: usa <<<<<<< BUSCAR, =======, >>>>>>> REEMPLAZAR"
    texto = original
    for buscar, reemplazar in bloques:
        if not buscar.strip():
            return original, "una edición tiene BUSCAR vacío: copia las líneas exactas que hay que cambiar"
        if texto.count(buscar) == 1:
            texto = texto.replace(buscar, reemplazar, 1)
            continue
        if texto.count(buscar) > 1:
            return original, _ambiguo(texto, buscar)
        lineas = texto.split("\n")
        objetivo = [l.strip() for l in buscar.strip("\n").split("\n")]
        n = len(objetivo)
        sitios = [i for i in range(len(lineas) - n + 1) if [l.strip() for l in lineas[i:i + n]] == objetivo]
        if len(sitios) != 1:
            primera = buscar.strip().splitlines()[0][:80]
            return original, (f"el texto de BUSCAR no aparece en el bloque ('{primera}'): BUSCAR tiene que copiar líneas del "
                              f"código actual de la función, no de la salida del programa ni del mensaje de error"
                              if not sitios else _ambiguo(texto, buscar))
        i = sitios[0]
        sangria_real = lineas[i][: len(lineas[i]) - len(lineas[i].lstrip())]
        nuevas = textwrap.dedent(reemplazar.strip("\n")).split("\n") if reemplazar.strip() else []
        lineas[i:i + n] = [(sangria_real + l) if l.strip() else "" for l in nuevas]
        texto = "\n".join(lineas)
    return texto, None


def aplicar_correccion(
    ctx: ToolContext, info: Any, objetivo: Any, codigo: Any, imports: Any = None, funciones: Any = None, obligado: Any = None,
    etiqueta: Any = None, vuelta: Any = None,
) -> dict[str, Any]:
    """Aplica la corrección propuesta al bloque de implementación o al de test, con hash esperado. El resultado lleva la
    vuelta y el test, para contar los intentos (ADR 0037)."""
    res = _aplicar_correccion(ctx, info, objetivo, codigo, imports, funciones, obligado, etiqueta)
    res.setdefault("test", info.get("test") if isinstance(info, dict) else None)
    if not res.get("objetivo"):  # a qué iba dirigido el intento, también si se rechazó (para contar intentos)
        dirigido = obligado if obligado in ("implementacion", "test") else normalize_ident(objetivo) if isinstance(objetivo, str) else None
        res["objetivo"] = dirigido if dirigido in ("implementacion", "test") else "implementacion"
    res["vuelta"] = vuelta
    res["etiqueta"] = etiqueta or "correccion"
    return res


def _aplicar_correccion(
    ctx: ToolContext, info: Any, objetivo: Any, codigo: Any, imports: Any = None, funciones: Any = None, obligado: Any = None,
    etiqueta: Any = None,
) -> dict[str, Any]:
    if not isinstance(info, dict) or not info.get("ok"):
        return {"ok": False, "error": "no hay contexto del fallo"}
    normalizaciones: list[str] = []
    # ADR 0041: el objetivo se decide por el contenido; la etiqueta del modelo solo desempata.
    contenido = _objetivo_por_contenido(info, codigo)
    etiqueta_modelo = normalize_ident(objetivo) if isinstance(objetivo, str) else None
    if obligado in ("implementacion", "test"):
        if contenido and contenido != obligado:
            nombre_bloque = "la implementación" if obligado == "implementacion" else "el test"
            return {"ok": False, "error": (f"el código que has devuelto es {'del test' if contenido == 'test' else 'de la implementación'}, "
                                           f"pero hay que corregir {nombre_bloque}: devuelve una edición BUSCAR/REEMPLAZAR de {nombre_bloque}"),
                    "objetivo": contenido, "test": info.get("test")}
        nuevo = obligado
    else:
        nuevo = contenido or (etiqueta_modelo if etiqueta_modelo in ("implementacion", "test") else None)
    if nuevo is None:
        return {"ok": False, "error": "no se sabe qué bloque corregir: devuelve la función corregida o una edición BUSCAR/REEMPLAZAR con líneas del código actual",
                "test": info.get("test")}
    if nuevo != etiqueta_modelo:
        normalizaciones.append(f"objetivo '{objetivo}' → '{nuevo}' ({'fijado por el motor' if obligado in ('implementacion', 'test') else 'por el contenido'})")
    objetivo = nuevo
    if isinstance(codigo, str) and _MARCA_BUSCAR in codigo:  # ADR 0035: la corrección es una edición del bloque actual
        base = info.get("impl_codigo") if objetivo == "implementacion" else info.get("test_codigo")
        if not base:
            return {"ok": False, "error": f"no se localizó el bloque de {'la implementación' if objetivo == 'implementacion' else 'el test'} sobre el que aplicar la edición"}
        codigo, err = aplicar_ediciones(base, strip_code_fences(codigo))
        if err:
            return {"ok": False, "error": err, "objetivo": objetivo, "test": info.get("test")}
        normalizaciones.append("edición BUSCAR/REEMPLAZAR aplicada")
    if objetivo == "implementacion":
        if not info.get("impl_bloque"):
            return {"ok": False, "error": "no se localizó la implementación; corrige el test"}
        if _plan_por_nombre(funciones).get(info["impl_bloque"].split(".")[-1], {}).get("generada"):
            return {"ok": False, "error": f"{info['impl_bloque']} la genera el motor y no se modifica: corrige la función de la orden"}
        nombre = info["impl_bloque"].split(".")[-1]
        current = ast.parse(textwrap.dedent(info["impl_codigo"])).body[0]
        if not isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return {"ok": False, "error": f"el fallo apunta a '{info['impl_bloque']}', que no es una función; corrige el test o la función que llama"}
        err, source, extra = _check_function(codigo, nombre, _arg_names(current), _plan_por_nombre(funciones), info["impl_archivo"], normalizaciones)  # type: ignore[arg-type]
        if err:
            return {"ok": False, "error": err}
        source, lines, _ = _preparar_imports(ctx, info["impl_archivo"], source, (list(imports) if isinstance(imports, list) else []) + extra, _plan_por_nombre(funciones))
        expected = info["impl_hash"]
        previo = ctx.read_text(info["impl_archivo"])
        if lines:
            imp = ensure_imports(ctx, info["impl_archivo"], lines)
            if not imp["ok"]:
                return {"ok": False, "error": f"imports: {imp['error']}"}
        res = replace_block(ctx, info["impl_archivo"], info["impl_bloque"], source, expected_hash=expected)
        if not res["ok"]:
            write_file(ctx, info["impl_archivo"], previo, overwrite=True)
        res.update(archivo=info["impl_archivo"], objetivo=etiqueta or "implementacion", test=info.get("test"), normalizaciones=normalizaciones)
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
        if _TEST_DEL_PLAN.search(nombre):  # ADR 0019/0033: los tests del plan y los escenarios del usuario no se tocan
            return {"ok": False, "error": f"{nombre} sale del contexto del usuario (ejemplos o escenarios) y no se puede modificar: corrige la implementación"}
        en_codigo, body, _ = _bloque_de_tests(tree)
        defs = [n for n in body if isinstance(n, ast.FunctionDef) and n.name == nombre]
        if len(defs) != 1:
            return {"ok": False, "error": f"el código debe contener el método {nombre} corregido (una sola vez)"}
        lines = text.splitlines(keepends=True)
        source = textwrap.dedent("".join(lines[_start(defs[0]) - 1 : defs[0].end_lineno]))
        previo = ctx.read_text(info["test_archivo"])
        imports = _imports_estandar(en_codigo)  # como en la inserción: a la cabecera, validados por ruff
        if imports:
            imp = ensure_imports(ctx, info["test_archivo"], imports)
            if not imp["ok"]:
                return {"ok": False, "error": f"imports: {imp['error']}"}
        res = replace_block(ctx, info["test_archivo"], info["test_bloque"], source, expected_hash=info["test_hash"])
        if not res["ok"]:
            ctx.safe_path(info["test_archivo"]).write_text(previo, encoding="utf-8")
        res.update(archivo=info["test_archivo"], objetivo="test", test=info.get("test"), normalizaciones=normalizaciones)
        return res
    return {"ok": False, "error": f"objetivo debe ser 'implementacion' o 'test', no {objetivo!r}"}


# --- Escenarios del usuario como tests de aceptación (ADR 0033) --------------------------------

MAX_ESCENARIOS = 5
ARCHIVO_ESCENARIOS = "tests/test_escenarios.py"
MAX_PASOS = 12
_NUMERO = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?")


def _numeros_del_texto(texto: str) -> set[float]:
    return {float(m.group().replace(",", ".")) for m in _NUMERO.finditer(texto)}


def _anclado(valor: Any, contexto: str, numeros: set[float]) -> str | None:
    """None si todos los números y textos del valor aparecen en el contexto; si no, el primero que no aparece."""
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, (int, float)):
        return None if any(abs(valor - n) < 1e-9 for n in numeros) else repr(valor)
    if isinstance(valor, str):
        return None if valor in contexto else repr(valor)
    if isinstance(valor, dict):
        for k, v in valor.items():
            if (err := _anclado(k, contexto, numeros) or _anclado(v, contexto, numeros)):
                return err
        return None
    if isinstance(valor, (list, tuple, set)):
        for v in valor:
            if (err := _anclado(v, contexto, numeros)):
                return err
        return None
    return repr(valor)


def validar_escenarios(ctx: ToolContext, escenarios: Any, funciones: Any, contexto: Any) -> dict[str, Any]:
    """ADR 0033/0034: valida los escenarios de una CLI traducidos a pasos {orden, salida, codigo_salida}. El modelo solo
    copia textos del escenario: la orden y la salida deben aparecer tal cual en el contexto, y el código de salida, si
    se indica, también. El motor construye la llamada main(argv)."""
    texto = " ".join(str(contexto or "").split())
    numeros = _numeros_del_texto(texto)
    if "main" not in _plan_por_nombre(funciones):
        return {"ok": False, "error": "el plan no tiene la función main de la CLI", "escenarios": []}
    if not isinstance(escenarios, list):
        return {"ok": False, "error": "escenarios debe ser una lista (vacía si el contexto no tiene escenarios de uso)", "escenarios": []}
    if len(escenarios) > MAX_ESCENARIOS:
        return {"ok": False, "error": f"como máximo {MAX_ESCENARIOS} escenarios", "escenarios": []}
    limpios: list[dict[str, Any]] = []
    for i, esc in enumerate(escenarios, start=1):
        pasos = esc.get("pasos") if isinstance(esc, dict) else None
        if not isinstance(pasos, list) or not pasos:
            return {"ok": False, "error": f"el escenario {i} no tiene pasos", "escenarios": []}
        if len(pasos) > MAX_PASOS:
            return {"ok": False, "error": f"el escenario {i} tiene más de {MAX_PASOS} pasos", "escenarios": []}
        pasos_ok: list[dict[str, Any]] = []
        for j, paso in enumerate(pasos, start=1):
            donde = f"escenario {i}, paso {j}"
            if not isinstance(paso, dict):
                return {"ok": False, "error": f"{donde}: debe ser un objeto", "escenarios": []}
            orden = " ".join(str(paso.get("orden") or "").split()).strip("`'\"")
            salida = " ".join(str(paso.get("salida") or "").split()).strip("`'\"")
            codigo = str(paso.get("codigo_salida") or "").strip()
            if not orden:
                return {"ok": False, "error": f"{donde}: falta la orden que escribe el usuario", "escenarios": []}
            if orden not in texto:
                return {"ok": False, "error": f"{donde}: la orden '{orden}' no aparece tal cual en el contexto: cópiala del escenario", "escenarios": []}
            try:
                argv = shlex.split(orden)
            except ValueError:
                return {"ok": False, "error": f"{donde}: la orden '{orden}' tiene comillas sin cerrar", "escenarios": []}
            limpio: dict[str, Any] = {"llamada": f"main({argv!r})", "orden": orden}
            if salida:
                if salida not in texto:
                    return {"ok": False, "error": f"{donde}: la salida '{salida}' no aparece tal cual en el contexto: copia el texto exacto del escenario", "escenarios": []}
                limpio["salida"] = salida
            if codigo:
                if not re.fullmatch(r"-?\d+", codigo):
                    return {"ok": False, "error": f"{donde}: codigo_salida debe ser un número entero (0 si va bien, 1 si hay error) o vacío", "escenarios": []}
                if (falta := _anclado(int(codigo), texto, numeros)):
                    return {"ok": False, "error": f"{donde}: el código de salida {falta} no aparece en el contexto", "escenarios": []}
                limpio["resultado"] = int(codigo)
            if "salida" not in limpio and "resultado" not in limpio:
                return {"ok": False, "error": f"{donde}: el paso no comprueba nada: indica la salida que el escenario dice que se ve", "escenarios": []}
            pasos_ok.append(limpio)
        limpios.append({"nombre": str(esc.get("nombre") or f"escenario {i}")[:120], "pasos": pasos_ok})
    return {"ok": True, "error": None, "escenarios": limpios}


def generar_tests_escenarios(ctx: ToolContext, escenarios: Any, funciones: Any) -> dict[str, Any]:
    """ADR 0033: escribe tests/test_escenarios.py con los escenarios validados, sin LLM. Cada escenario se ejecuta en su
    propio directorio temporal (los ficheros de datos empiezan vacíos) y captura la salida por consola."""
    if not isinstance(escenarios, list) or not escenarios:
        return {"ok": True, "error": None, "escenarios": 0, "archivo": None}
    plan = _plan_por_nombre(funciones)
    usadas = sorted({ast.parse(p["llamada"], mode="eval").body.func.id for e in escenarios for p in e["pasos"]})
    por_modulo: dict[str, list[str]] = {}
    for nombre in usadas:
        por_modulo.setdefault(_modulo(plan[nombre]), []).append(nombre)
    lineas = [
        '"""Escenarios de uso del contexto del usuario (ADR 0033): los genera el motor y no se modifican."""',
        "",
        "import contextlib",
        "import difflib",
        "import io",
        "import os",
        "import tempfile",
        "import unittest",
        "",
        *[f"from {mod} import {', '.join(nombres)}" for mod, nombres in sorted(por_modulo.items())],
        "",
        "",
        "def _casi_igual(a, b):",
        "    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):",
        "        return abs(a - b) <= 0.006",
        "    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):",
        "        return len(a) == len(b) and all(_casi_igual(x, y) for x, y in zip(a, b))",
        "    if isinstance(a, dict) and isinstance(b, dict):",
        "        return a.keys() == b.keys() and all(_casi_igual(a[k], b[k]) for k in a)",
        "    return a == b",
        "",
        "",
        "def _diferencia(orden, esperado, salida):",
        '    """Mensaje de fallo útil: la línea escrita más parecida a la esperada y el fragmento en que difieren."""',
        "    lineas = [l for l in salida.splitlines() if l.strip()] or ['(nada)']",
        "    parecida = max(lineas, key=lambda l: difflib.SequenceMatcher(None, l, esperado).ratio())",
        "    m = difflib.SequenceMatcher(None, esperado, parecida)",
        "    trozos = [f'{esperado[a1:a2]!r} → {parecida[b1:b2]!r}' for op, a1, a2, b1, b2 in m.get_opcodes() if op != 'equal']",
        "    parecidas = difflib.SequenceMatcher(None, esperado, parecida).ratio() >= 0.6  # si son muy distintas, los trozos no ayudan",
        "    return (f'la orden {orden!r} debía escribir {esperado!r} y escribió {parecida!r}'",
        "            + (f' (difieren en: {\", \".join(trozos)})' if trozos and parecidas and parecida != '(nada)' else ''))",
        "",
        "",
        "class TestEscenarios(unittest.TestCase):",
        "    def setUp(self):",
        "        self._previo = os.getcwd()",
        "        self._tmp = tempfile.TemporaryDirectory()",
        "        os.chdir(self._tmp.name)",
        "",
        "    def tearDown(self):",
        "        os.chdir(self._previo)",
        "        self._tmp.cleanup()",
    ]
    for i, esc in enumerate(escenarios, start=1):
        lineas += ["", f"    def test_escenario_{i}(self):", f"        {esc['nombre']!r}"]
        for j, paso in enumerate(esc["pasos"], start=1):
            destino = paso.get("como") or f"_r{j}"
            argv = ast.literal_eval(paso["llamada"][len("main("):-1]) if paso["llamada"].startswith("main(") else []
            funcion_orden = f"orden_{normalize_ident(argv[0])}" if argv and f"orden_{normalize_ident(argv[0])}" in plan else None
            etiqueta = f"[{funcion_orden}] " if funcion_orden else ""  # ADR 0036: la corrección va a la función de la orden
            lineas.append(f"        # paso {j}")
            lineas.append("        salida = io.StringIO()")
            if "excepcion" in paso:
                lineas += [
                    "        with contextlib.redirect_stdout(salida):",
                    f"            with self.assertRaises({paso['excepcion']}):",
                    f"                {paso['llamada']}",
                ]
            else:
                lineas += ["        with contextlib.redirect_stdout(salida):", f"            {destino} = {paso['llamada']}"]
            # Primero lo que escribió (lo más informativo para corregir) y después lo que devolvió.
            if "salida" in paso:
                orden = paso.get("orden") or paso["llamada"]
                lineas.append(f"        self.assertIn({paso['salida']!r}, salida.getvalue(), "
                              f"{etiqueta!r} + _diferencia({orden!r}, {paso['salida']!r}, salida.getvalue()))")
            if "resultado" in paso and "excepcion" not in paso:
                mensaje = f"{etiqueta}{paso.get('orden') or paso['llamada']}: el escenario dice que devuelve {paso['resultado']!r} y devolvió "
                lineas.append(f"        self.assertTrue(_casi_igual({destino}, {paso['resultado']!r}), "
                              f"{mensaje!r} + repr({destino}) + '; escribió: ' + repr(salida.getvalue()))")
    lineas += ["", "", 'if __name__ == "__main__":', "    unittest.main()", ""]
    res = write_file(ctx, ARCHIVO_ESCENARIOS, "\n".join(lineas), overwrite=True)
    res.update(escenarios=len(escenarios), archivo=ARCHIVO_ESCENARIOS)
    return res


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
            if fija and "." not in fija:  # H021: clave sin entidad -> entrada.<clave>
                fija = f"entrada.{fija}"
            if _FACT_KEY.match(fija):
                normalizaciones.append(f"{clave} → {fija}")
                if isinstance(condicion, str):
                    # solo apariciones completas (no dentro de otra clave con puntos)
                    condicion = re.sub(rf"(?<![\w.]){re.escape(clave)}(?![\w])", fija, condicion)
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


TIPOS_REVISION = ("falta_parametro", "unidades", "contradice_contexto", "nombre_confuso")


def catalogo_plan(ctx: ToolContext, funciones: Any, excluir: str | None = None) -> list[str]:
    """Catálogo de las funciones del plan (import, firma y contrato), salvo la indicada."""
    return catalogo(funciones, excluir=excluir)


def registrar_revision(ctx: ToolContext, acumulado: Any, fn: Any, problemas: Any) -> list[str]:
    """ADR 0025: acumula los problemas de revisión de una función; descarta los que no tienen tipo válido o detalle."""
    lista = [x for x in acumulado if isinstance(x, str)] if isinstance(acumulado, list) else []
    for p in problemas if isinstance(problemas, list) else []:
        if not isinstance(p, dict) or p.get("tipo") not in TIPOS_REVISION:
            continue
        detalle = str(p.get("detalle") or "").strip()
        if detalle:
            lista.append(f"{fn}: {p['tipo']} — {detalle[:200]}")
    return lista


def register(registry: ToolRegistry) -> None:
    from braincontext.codetools import ruff_path

    ruff_path()  # ADR 0029: ruff es obligatorio para dev_python; si falta, el dominio no carga
    registry.register("validar_plan", validar_plan)
    registry.register("contexto_funcion", contexto_funcion)
    registry.register("contexto_fallo", contexto_fallo)
    registry.register("objetivo_obligado", objetivo_obligado)
    registry.register("stub_funcion", stub_funcion)
    registry.register("elegir_fallo", elegir_fallo)
    registry.register("crear_estructura", crear_estructura, effect="write")
    registry.register("insertar_test", insertar_test, effect="write")
    registry.register("validar_escenarios", validar_escenarios)
    registry.register("implementar_mejor", implementar_mejor, effect="write")
    registry.register("aplicar_mejor_correccion", aplicar_mejor_correccion, effect="write")
    registry.register("registrar_intento", registrar_intento)
    registry.register("tests_en_cuarentena", tests_en_cuarentena)
    registry.register("secciones_contexto", secciones_contexto)
    registry.register("generar_tests_escenarios", generar_tests_escenarios, effect="write")
    registry.register("tests_desde_ejemplos", tests_desde_ejemplos, effect="write")
    registry.register("validar_ejemplos", validar_ejemplos)
    registry.register("catalogo_plan", catalogo_plan)
    registry.register("registrar_revision", registrar_revision)
    registry.register("implementar_funcion", implementar_funcion, effect="write")
    registry.register("aplicar_correccion", aplicar_correccion, effect="write")
    registry.register("construir_celula_regla", construir_celula_regla, effect="write")
    registry.register("cerrar_red", cerrar_red, effect="write")
