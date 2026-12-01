"""Registro de herramientas (percepción del entorno) y herramientas incluidas.

Las herramientas las declara cada célula en `sense` y las ejecuta el motor, nunca el LLM (ADR 0002).
Un dominio puede registrar las suyas en `tools.py` con `register(registry)` (ADR 0004).

Contrato de una herramienta: `fn(ctx: ToolContext, **args) -> valor JSON`.
Si no puede producir un resultado, lanza ToolError.
"""

from __future__ import annotations

import ast
import inspect
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable


class ToolError(Exception):
    """La herramienta no pudo producir un resultado."""


@dataclass(frozen=True)
class ToolContext:
    project_root: Path

    def safe_path(self, rel_path: str) -> Path:
        root = self.project_root.resolve()
        target = (root / rel_path).resolve()
        if not target.is_relative_to(root):
            raise ToolError(f"ruta fuera del proyecto: {rel_path}")
        return target

    def read_text(self, rel_path: str) -> str:
        path = self.safe_path(rel_path)
        if not path.is_file():
            raise ToolError(f"fichero no encontrado: {rel_path}")
        return path.read_text(encoding="utf-8", errors="replace")


ToolFn = Callable[..., Any]


EFFECTS = (None, "write", "exec")


@dataclass(frozen=True)
class Tool:
    name: str
    fn: ToolFn
    description: str
    effect: str | None = None  # None (solo lectura) | "write" | "exec"  (ADR 0008)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, name: str, fn: ToolFn, description: str = "", effect: str | None = None) -> None:
        if name in self._tools:
            raise ValueError(f"herramienta duplicada: {name}")
        if effect not in EFFECTS:
            raise ValueError(f"efecto desconocido '{effect}' para {name}; usa {EFFECTS}")
        self._tools[name] = Tool(name, fn, description or (inspect.getdoc(fn) or "").split("\n")[0], effect)

    def __contains__(self, name: str) -> bool:
        return name in self._tools

    def effect_of(self, name: str) -> str | None:
        return self._tools[name].effect

    def names(self) -> list[str]:
        return sorted(self._tools)

    def describe(self) -> dict[str, str]:
        return {name: self._tools[name].description for name in self.names()}

    def call(self, name: str, ctx: ToolContext, args: dict[str, Any]) -> Any:
        if name not in self._tools:
            raise ToolError(f"herramienta no registrada: {name}")
        try:
            return self._tools[name].fn(ctx, **args)
        except ToolError:
            raise
        except TypeError as exc:
            raise ToolError(f"argumentos inválidos para {name}: {exc}") from exc
        except Exception as exc:  # una herramienta defectuosa no tumba la red: queda como error del paso
            raise ToolError(f"fallo interno en {name}: {type(exc).__name__}: {exc}") from exc


# --- Herramientas incluidas ---------------------------------------------------

_SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "env", "dist", "build", ".brain_cache"}
_MAX_FILE_BYTES = 512_000


def _python_assignment(tree: ast.Module, symbol: str) -> ast.expr | None:
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == symbol:
                    return node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == symbol:
            return node.value
    return None


def read_constant(ctx: ToolContext, file_path: str, symbol: str) -> Any:
    """Valor literal de una constante de nivel superior en un fichero Python."""
    source = ctx.read_text(file_path)
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ToolError(f"{file_path} no es Python válido: {exc.msg}") from exc
    value_node = _python_assignment(tree, symbol)
    if value_node is None:
        raise ToolError(f"símbolo no encontrado: {symbol} en {file_path}")
    try:
        return ast.literal_eval(value_node)
    except ValueError as exc:
        raise ToolError(f"{symbol} no es un literal: {ast.unparse(value_node)}") from exc


def resolve_symbol(ctx: ToolContext, file_path: str, symbol: str) -> str:
    """Código fuente de un símbolo (función, clase o asignación) por nombre, sin números de línea."""
    source = ctx.read_text(file_path)
    lines = source.splitlines()
    if file_path.endswith(".py"):
        try:
            tree = ast.parse(source)
        except SyntaxError:
            tree = None
        if tree is not None:
            for node in ast.walk(tree):
                name: str | None = None
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = node.name
                elif isinstance(node, ast.Assign):
                    name = next((t.id for t in node.targets if isinstance(t, ast.Name) and t.id == symbol), None)
                elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                    name = node.target.id
                if name == symbol:
                    return "\n".join(lines[node.lineno - 1 : (node.end_lineno or node.lineno)])
    pattern = re.compile(rf"\b{re.escape(symbol)}\b")
    for idx, line in enumerate(lines):
        if pattern.search(line):
            return "\n".join(lines[max(0, idx - 1) : idx + 12])
    raise ToolError(f"símbolo no encontrado: {symbol} en {file_path}")


def list_symbols(ctx: ToolContext, file_path: str) -> list[str]:
    """Nombres de símbolos de nivel superior de un fichero."""
    source = ctx.read_text(file_path)
    if file_path.endswith(".py"):
        try:
            tree = ast.parse(source)
        except SyntaxError:
            tree = None
        if tree is not None:
            names: list[str] = []
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    names.append(node.name)
                elif isinstance(node, ast.Assign):
                    names.extend(t.id for t in node.targets if isinstance(t, ast.Name))
                elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                    names.append(node.target.id)
            return names
    pattern = r"^\s*(?:def|async def|class|fn|func|struct|enum|interface|const|let|var)\s+([A-Za-z_]\w*)"
    return [m.group(1) for m in re.finditer(pattern, source, re.M)]


def _iter_project_files(ctx: ToolContext):
    root = ctx.project_root.resolve()
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part in _SKIP_DIRS for part in rel.parts):
            continue
        if path.is_file() and path.stat().st_size <= _MAX_FILE_BYTES:
            yield rel, path


def search_text(ctx: ToolContext, query: str, file_path: str | None = None, regex: bool = False, max_hits: int = 20) -> list[dict[str, Any]]:
    """Líneas que contienen un texto (o regex) en un fichero o en todo el proyecto, en orden estable."""
    pattern = re.compile(query if regex else re.escape(query))
    files = [(Path(file_path), ctx.safe_path(file_path))] if file_path else list(_iter_project_files(ctx))
    hits: list[dict[str, Any]] = []
    for rel, path in files:
        if not path.is_file():
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
            if pattern.search(line):
                hits.append({"file_path": str(rel), "line": n, "text": line.strip()[:200]})
                if len(hits) >= max_hits:
                    return hits
    return hits


def file_exists(ctx: ToolContext, file_path: str) -> bool:
    """Si existe un fichero dentro del proyecto."""
    return ctx.safe_path(file_path).is_file()


def builtin_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register("read_constant", read_constant)
    registry.register("resolve_symbol", resolve_symbol)
    registry.register("list_symbols", list_symbols)
    registry.register("search_text", search_text)
    registry.register("file_exists", file_exists)
    from .codetools import register_code_tools  # import tardío: codetools depende de este módulo

    register_code_tools(registry)
    return registry
