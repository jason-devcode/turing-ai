"""Lenguaje de expresiones seguro sobre la pizarra de facts (ADR 0004).

Subconjunto de la sintaxis de expresiones de Python evaluado con `ast` y lista blanca.
Los nombres con puntos (`regla.ok`) se resuelven como claves de facts.
"""

from __future__ import annotations

import ast
import json
from functools import lru_cache
from typing import Any, Callable, Mapping


class ExprError(Exception):
    """Expresión inválida o error al evaluarla."""


class MissingFact(ExprError):
    """La expresión lee un fact que no existe en la pizarra."""

    def __init__(self, key: str) -> None:
        super().__init__(f"fact inexistente: {key}")
        self.key = key


_LITERAL_NAMES: dict[str, Any] = {"true": True, "false": False, "null": None}

_PURE_FUNCS: dict[str, Callable[..., Any]] = {
    "len": len,
    "all": all,
    "any": any,
    "sum": sum,
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "sorted": sorted,
}
# Funciones que necesitan acceso a la pizarra; reciben la clave como texto.
_FACT_FUNCS = {"has", "get"}
FUNCTION_NAMES = frozenset(_PURE_FUNCS) | _FACT_FUNCS

_BIN_OPS: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
}
_CMP_OPS: dict[type, Callable[[Any, Any], bool]] = {
    ast.Eq: lambda a, b: a == b,
    ast.NotEq: lambda a, b: a != b,
    ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b,
    ast.Gt: lambda a, b: a > b,
    ast.GtE: lambda a, b: a >= b,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
    ast.Is: lambda a, b: a is b,
    ast.IsNot: lambda a, b: a is not b,
}


def _dotted_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base is not None else None
    return None


def _check_node(node: ast.AST) -> None:
    """Valida recursivamente que el árbol solo use construcciones permitidas."""
    if isinstance(node, ast.Expression):
        _check_node(node.body)
    elif isinstance(node, ast.Constant):
        if not isinstance(node.value, (str, int, float, bool, type(None))):
            raise ExprError(f"literal no permitido: {node.value!r}")
    elif isinstance(node, (ast.Name, ast.Attribute)):
        if _dotted_name(node) is None:
            raise ExprError("solo se permiten nombres de facts (a.b.c), no atributos de objetos")
    elif isinstance(node, ast.BoolOp):
        for v in node.values:
            _check_node(v)
    elif isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.Not, ast.USub, ast.UAdd)):
            raise ExprError(f"operador unario no permitido: {type(node.op).__name__}")
        _check_node(node.operand)
    elif isinstance(node, ast.BinOp):
        if type(node.op) not in _BIN_OPS:
            raise ExprError(f"operador no permitido: {type(node.op).__name__}")
        _check_node(node.left)
        _check_node(node.right)
    elif isinstance(node, ast.Compare):
        for op in node.ops:
            if type(op) not in _CMP_OPS:
                raise ExprError(f"comparador no permitido: {type(op).__name__}")
        _check_node(node.left)
        for c in node.comparators:
            _check_node(c)
    elif isinstance(node, ast.IfExp):
        _check_node(node.test)
        _check_node(node.body)
        _check_node(node.orelse)
    elif isinstance(node, (ast.List, ast.Tuple)):
        for e in node.elts:
            _check_node(e)
    elif isinstance(node, ast.Dict):
        for k, v in zip(node.keys, node.values):
            if k is None:
                raise ExprError("desempaquetado (**) no permitido")
            _check_node(k)
            _check_node(v)
    elif isinstance(node, ast.Subscript):
        if isinstance(node.slice, ast.Slice):
            raise ExprError("slices no permitidos")
        _check_node(node.value)
        _check_node(node.slice)
    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTION_NAMES:
            raise ExprError(f"función no permitida; disponibles: {sorted(FUNCTION_NAMES)}")
        if node.keywords:
            raise ExprError("argumentos con nombre no permitidos")
        for a in node.args:
            if isinstance(a, ast.Starred):
                raise ExprError("desempaquetado (*) no permitido")
            _check_node(a)
        if node.func.id in _FACT_FUNCS:
            if not node.args or not (isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                raise ExprError(f"{node.func.id}() requiere la clave del fact como texto literal")
    else:
        raise ExprError(f"construcción no permitida: {type(node).__name__}")


@lru_cache(maxsize=1024)
def compile_expr(source: str) -> ast.Expression:
    """Analiza y valida una expresión. Lanza ExprError si no es válida."""
    try:
        tree = ast.parse(source.strip(), mode="eval")
    except SyntaxError as exc:
        raise ExprError(f"sintaxis inválida en '{source}': {exc.msg}") from exc
    _check_node(tree)
    return tree


def referenced_facts(source: str) -> list[str]:
    """Claves de facts que lee una expresión (para documentación y validación)."""
    keys: list[str] = []

    def visit(node: ast.AST) -> None:
        if isinstance(node, (ast.Name, ast.Attribute)):
            name = _dotted_name(node)
            if name is not None and name not in _LITERAL_NAMES and name not in FUNCTION_NAMES:
                if name not in keys:
                    keys.append(name)
                return
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FACT_FUNCS:
            key = node.args[0].value  # validado en compile_expr
            if key not in keys:
                keys.append(key)
            return
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(compile_expr(source))
    return keys


def evaluate(source: str, facts: Mapping[str, Any]) -> Any:
    """Evalúa una expresión sobre los facts. Lanza MissingFact o ExprError."""
    return _Evaluator(facts).eval(compile_expr(source).body)


class _Evaluator:
    def __init__(self, facts: Mapping[str, Any]) -> None:
        self.facts = facts

    def eval(self, node: ast.AST) -> Any:
        try:
            return self._eval(node)
        except ExprError:
            raise
        except (TypeError, ValueError, ZeroDivisionError, KeyError, IndexError) as exc:
            raise ExprError(f"{type(exc).__name__}: {exc}") from exc

    def _eval(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, (ast.Name, ast.Attribute)):
            key = _dotted_name(node)
            assert key is not None
            if key in _LITERAL_NAMES:
                return _LITERAL_NAMES[key]
            if key not in self.facts:
                raise MissingFact(key)
            return self.facts[key]
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                result: Any = True
                for v in node.values:
                    result = self._eval(v)
                    if not result:
                        return result
                return result
            result = False
            for v in node.values:
                result = self._eval(v)
                if result:
                    return result
            return result
        if isinstance(node, ast.UnaryOp):
            operand = self._eval(node.operand)
            if isinstance(node.op, ast.Not):
                return not operand
            if isinstance(node.op, ast.USub):
                return -operand
            return +operand
        if isinstance(node, ast.BinOp):
            return _BIN_OPS[type(node.op)](self._eval(node.left), self._eval(node.right))
        if isinstance(node, ast.Compare):
            left = self._eval(node.left)
            for op, comp in zip(node.ops, node.comparators):
                right = self._eval(comp)
                if not _CMP_OPS[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return self._eval(node.body) if self._eval(node.test) else self._eval(node.orelse)
        if isinstance(node, (ast.List, ast.Tuple)):
            return [self._eval(e) for e in node.elts]
        if isinstance(node, ast.Dict):
            return {self._eval(k): self._eval(v) for k, v in zip(node.keys, node.values)}  # type: ignore[arg-type]
        if isinstance(node, ast.Subscript):
            return self._eval(node.value)[self._eval(node.slice)]
        if isinstance(node, ast.Call):
            name = node.func.id  # type: ignore[attr-defined]
            args = [self._eval(a) for a in node.args]
            if name == "has":
                return args[0] in self.facts
            if name == "get":
                return self.facts.get(args[0], args[1] if len(args) > 1 else None)
            return _PURE_FUNCS[name](*args)
        raise ExprError(f"construcción no permitida: {type(node).__name__}")


# --- Plantillas -------------------------------------------------------------


def _split_template(template: str) -> list[tuple[bool, str]]:
    """Divide una plantilla en trozos (es_expresión, texto). `{{` y `}}` son llaves literales."""
    parts: list[tuple[bool, str]] = []
    buf: list[str] = []
    i = 0
    n = len(template)
    while i < n:
        ch = template[i]
        if ch == "{" and i + 1 < n and template[i + 1] == "{":
            buf.append("{")
            i += 2
            continue
        if ch == "}" and i + 1 < n and template[i + 1] == "}":
            buf.append("}")
            i += 2
            continue
        if ch == "{":
            depth = 1
            j = i + 1
            quote: str | None = None
            while j < n and depth:
                c = template[j]
                if quote:
                    if c == quote:
                        quote = None
                elif c in "'\"":
                    quote = c
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                j += 1
            if depth:
                raise ExprError(f"llave sin cerrar en plantilla: {template!r}")
            if buf:
                parts.append((False, "".join(buf)))
                buf = []
            parts.append((True, template[i + 1 : j - 1]))
            i = j
            continue
        if ch == "}":
            raise ExprError(f"'}}' sin abrir en plantilla (usa '}}}}'): {template!r}")
        buf.append(ch)
        i += 1
    if buf:
        parts.append((False, "".join(buf)))
    return parts


def template_expressions(template: str) -> list[str]:
    """Expresiones contenidas en una plantilla (validadas)."""
    exprs = [text for is_expr, text in _split_template(template) if is_expr]
    for e in exprs:
        compile_expr(e)
    return exprs


def format_value(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def render_template(template: str, facts: Mapping[str, Any]) -> tuple[str, list[str]]:
    """Rellena `{expr}` con valores. Devuelve (texto, facts que faltaban). Lo que falta se muestra como '?'."""
    out: list[str] = []
    missing: list[str] = []
    for is_expr, text in _split_template(template):
        if not is_expr:
            out.append(text)
            continue
        try:
            out.append(format_value(evaluate(text, facts)))
        except MissingFact as exc:
            missing.append(exc.key)
            out.append("?")
    return "".join(out), missing


def render_value(value: Any, facts: Mapping[str, Any]) -> Any:
    """Resuelve plantillas dentro de argumentos (str, list, dict).

    Un texto que es exactamente "{expr}" devuelve el valor tal cual (sin convertir a texto).
    """
    if isinstance(value, str):
        parts = _split_template(value)
        if len(parts) == 1 and parts[0][0]:
            return evaluate(parts[0][1], facts)
        text, missing = render_template(value, facts)
        if missing:
            raise MissingFact(missing[0])
        return text
    if isinstance(value, list):
        return [render_value(v, facts) for v in value]
    if isinstance(value, dict):
        return {k: render_value(v, facts) for k, v in value.items()}
    return value


def value_templates(value: Any) -> list[str]:
    """Plantillas contenidas en un valor de argumentos (para validarlas al cargar)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [t for v in value for t in value_templates(v)]
    if isinstance(value, dict):
        return [t for v in value.values() for t in value_templates(v)]
    return []
