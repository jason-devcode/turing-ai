"""Especificación declarativa de células y dominios, con validación al cargar (ADR 0004)."""

from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .expr import ExprError, compile_expr, template_expressions, value_templates
from .tools import ToolRegistry, builtin_registry


class SpecError(Exception):
    """La red de células no es válida. Contiene todos los errores encontrados."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("red de células inválida:\n" + "\n".join(f"  - {e}" for e in errors))
        self.errors = errors


@dataclass(frozen=True)
class SenseSpec:
    tool: str
    args: dict[str, Any]
    as_key: str


@dataclass(frozen=True)
class LlmSpec:
    instructions: str
    inputs: list[str]
    output: dict[str, dict[str, Any]]
    max_retries: int = 2


@dataclass(frozen=True)
class ScoreTerm:
    when: str
    weight: float


@dataclass(frozen=True)
class CheckSpec:
    id: str
    as_key: str
    expr: str | None = None
    score: list[ScoreTerm] | None = None
    threshold: float | None = None


@dataclass(frozen=True)
class EdgeSpec:
    next: str
    when: str | None = None


@dataclass
class CellSpec:
    id: str
    description: str = ""
    sense: list[SenseSpec] = field(default_factory=list)
    llm: LlmSpec | None = None
    checks: list[CheckSpec] = field(default_factory=list)
    writes: dict[str, str] = field(default_factory=dict)
    conclusion: str | None = None
    edges: list[EdgeSpec] = field(default_factory=list)
    edge_mode: str = "all"
    summary: str | None = None
    source: Path | None = None


@dataclass
class Domain:
    name: str
    root: Path
    entry: str
    facts: dict[str, Any]
    project_root: Path
    cells: dict[str, CellSpec]
    tools: ToolRegistry
    description: str = ""

    @property
    def uses_llm(self) -> bool:
        return any(c.llm is not None for c in self.cells.values())


_CELL_KEYS = {"id", "description", "sense", "llm", "checks", "writes", "conclusion", "edges", "summary"}
_DOMAIN_KEYS = {"name", "description", "entry", "facts", "project_root"}
_JSON_TYPES = {"string", "number", "integer", "boolean", "array", "object", "null"}
_SCHEMA_KEYS = {"type", "enum", "minimum", "maximum", "items", "description"}


class _Collector:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def add(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def expr(self, where: str, source: Any) -> None:
        if not isinstance(source, str) or not source.strip():
            self.add(where, "se esperaba una expresión (texto no vacío)")
            return
        try:
            compile_expr(source)
        except ExprError as exc:
            self.add(where, str(exc))

    def template(self, where: str, source: Any) -> None:
        if not isinstance(source, str):
            self.add(where, "se esperaba una plantilla de texto")
            return
        try:
            template_expressions(source)
        except ExprError as exc:
            self.add(where, str(exc))


def _parse_cell(data: Any, source: Path, c: _Collector) -> CellSpec | None:
    where = source.name
    if not isinstance(data, dict):
        c.add(where, "una célula debe ser un objeto JSON")
        return None
    unknown = set(data) - _CELL_KEYS
    if unknown:
        c.add(where, f"claves desconocidas {sorted(unknown)}; permitidas: {sorted(_CELL_KEYS)}")
    cell_id = data.get("id")
    if not isinstance(cell_id, str) or not cell_id.isidentifier():
        c.add(where, "'id' obligatorio, con formato de identificador (letras, números y _)")
        return None
    where = f"{source.name} ({cell_id})"

    sense: list[SenseSpec] = []
    for i, item in enumerate(data.get("sense", [])):
        w = f"{where} sense[{i}]"
        if not isinstance(item, dict) or not isinstance(item.get("tool"), str) or not isinstance(item.get("as"), str):
            c.add(w, "requiere 'tool' y 'as'")
            continue
        args = item.get("args", {})
        if not isinstance(args, dict):
            c.add(w, "'args' debe ser un objeto")
            continue
        for t in value_templates(args):
            c.template(f"{w}.args", t)
        sense.append(SenseSpec(item["tool"], args, item["as"]))

    llm: LlmSpec | None = None
    if "llm" in data:
        raw = data["llm"]
        w = f"{where} llm"
        errors_before = len(c.errors)
        if not isinstance(raw, dict):
            c.add(w, "debe ser un objeto")
        else:
            instructions = raw.get("instructions")
            if isinstance(instructions, list):
                instructions = "\n".join(str(x) for x in instructions)
            inputs = raw.get("inputs", [])
            output = raw.get("output")
            if not isinstance(instructions, str) or not instructions.strip():
                c.add(w, "'instructions' obligatorio")
            if not isinstance(inputs, list) or not all(isinstance(x, str) for x in inputs):
                c.add(w, "'inputs' debe ser una lista de claves de facts")
            if not isinstance(output, dict) or not output:
                c.add(w, "'output' obligatorio: {propiedad: {type, enum, ...}}")
            else:
                for prop, schema in output.items():
                    if not isinstance(schema, dict):
                        c.add(f"{w}.output.{prop}", "debe ser un objeto de esquema")
                        continue
                    extra = set(schema) - _SCHEMA_KEYS
                    if extra:
                        c.add(f"{w}.output.{prop}", f"claves de esquema no soportadas {sorted(extra)}")
                    types = schema.get("type")
                    types_list = types if isinstance(types, list) else [types]
                    if "enum" not in schema and not all(t in _JSON_TYPES for t in types_list):
                        c.add(f"{w}.output.{prop}", f"'type' debe ser uno de {sorted(_JSON_TYPES)} (o usar 'enum')")
            if len(c.errors) == errors_before:
                llm = LlmSpec(instructions, inputs, output, int(raw.get("max_retries", 2)))  # type: ignore[arg-type]

    checks: list[CheckSpec] = []
    seen_checks: set[str] = set()
    for i, item in enumerate(data.get("checks", [])):
        w = f"{where} checks[{i}]"
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            c.add(w, "requiere 'id'")
            continue
        if item["id"] in seen_checks:
            c.add(w, f"id de check duplicado: {item['id']}")
        seen_checks.add(item["id"])
        as_key = item.get("as") or f"{cell_id}.{item['id']}"
        if "expr" in item and "score" not in item:
            c.expr(f"{w}.expr", item["expr"])
            checks.append(CheckSpec(item["id"], as_key, expr=item["expr"]))
        elif "score" in item and "expr" not in item:
            terms: list[ScoreTerm] = []
            for j, term in enumerate(item["score"] if isinstance(item["score"], list) else []):
                if not isinstance(term, dict) or not isinstance(term.get("weight"), (int, float)):
                    c.add(f"{w}.score[{j}]", "requiere 'when' y 'weight' numérico")
                    continue
                c.expr(f"{w}.score[{j}].when", term.get("when"))
                terms.append(ScoreTerm(term.get("when", ""), float(term["weight"])))
            if not isinstance(item.get("threshold"), (int, float)):
                c.add(w, "una heurística con 'score' requiere 'threshold' numérico")
            checks.append(CheckSpec(item["id"], as_key, score=terms, threshold=float(item.get("threshold") or 0)))
        else:
            c.add(w, "usa 'expr' (regla) o 'score' + 'threshold' (heurística), no ambos")

    writes = data.get("writes", {})
    if not isinstance(writes, dict):
        c.add(f"{where} writes", "debe ser un objeto {clave: expresión}")
        writes = {}
    for key, src in writes.items():
        c.expr(f"{where} writes.{key}", src)

    for key in ("conclusion", "summary"):
        if key in data:
            c.template(f"{where} {key}", data[key])

    edges: list[EdgeSpec] = []
    edge_mode = "all"
    raw_edges = data.get("edges", [])
    if isinstance(raw_edges, dict):
        edge_mode = raw_edges.get("mode", "all")
        raw_edges = raw_edges.get("to", [])
    if edge_mode not in {"all", "first"}:
        c.add(f"{where} edges.mode", "debe ser 'all' o 'first'")
    for i, item in enumerate(raw_edges if isinstance(raw_edges, list) else []):
        w = f"{where} edges[{i}]"
        if isinstance(item, str):
            edges.append(EdgeSpec(item))
            continue
        if not isinstance(item, dict) or not isinstance(item.get("next"), str):
            c.add(w, "requiere 'next' (id de célula)")
            continue
        if "when" in item:
            c.expr(f"{w}.when", item["when"])
        edges.append(EdgeSpec(item["next"], item.get("when")))

    return CellSpec(
        id=cell_id,
        description=str(data.get("description", "")),
        sense=sense,
        llm=llm,
        checks=checks,
        writes=dict(writes),
        conclusion=data.get("conclusion"),
        edges=edges,
        edge_mode=edge_mode,
        summary=data.get("summary"),
        source=source,
    )


def _load_domain_tools(domain_dir: Path, registry: ToolRegistry, c: _Collector) -> None:
    tools_path = domain_dir / "tools.py"
    if not tools_path.is_file():
        return
    module_name = f"braincontext_domain_{domain_dir.name}_tools"
    spec = importlib.util.spec_from_file_location(module_name, tools_path)
    if spec is None or spec.loader is None:
        c.add("tools.py", "no se pudo cargar")
        return
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    register = getattr(module, "register", None)
    if not callable(register):
        c.add("tools.py", "debe definir register(registry)")
        return
    register(registry)


def load_domain(domain_dir: str | Path) -> Domain:
    """Carga y valida un dominio completo. Lanza SpecError con todos los problemas encontrados."""
    root = Path(domain_dir).resolve()
    c = _Collector()

    meta_path = root / "domain.json"
    if not meta_path.is_file():
        raise SpecError([f"falta {meta_path}"])
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    unknown = set(meta) - _DOMAIN_KEYS
    if unknown:
        c.add("domain.json", f"claves desconocidas {sorted(unknown)}; permitidas: {sorted(_DOMAIN_KEYS)}")
    facts = meta.get("facts", {})
    if not isinstance(facts, dict):
        c.add("domain.json", "'facts' debe ser un objeto {clave: valor}")
        facts = {}

    registry = builtin_registry()
    _load_domain_tools(root, registry, c)

    cells: dict[str, CellSpec] = {}
    cells_dir = root / "cells"
    for path in sorted(cells_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            c.add(path.name, f"JSON inválido: {exc}")
            continue
        cell = _parse_cell(data, path, c)
        if cell is None:
            continue
        if cell.id in cells:
            c.add(path.name, f"id duplicado '{cell.id}' (también en {cells[cell.id].source.name})")  # type: ignore[union-attr]
            continue
        cells[cell.id] = cell

    entry = meta.get("entry")
    if not cells:
        c.add("cells/", "no hay células")
    elif entry not in cells:
        c.add("domain.json", f"'entry' debe ser una célula existente; recibido {entry!r}")

    for cell in cells.values():
        for edge in cell.edges:
            if edge.next not in cells:
                c.add(f"{cell.source.name} ({cell.id})", f"arista hacia célula inexistente '{edge.next}'")  # type: ignore[union-attr]
        for s in cell.sense:
            if s.tool not in registry:
                c.add(f"{cell.source.name} ({cell.id})", f"herramienta no registrada '{s.tool}'; disponibles: {registry.names()}")  # type: ignore[union-attr]

    if c.errors:
        raise SpecError(c.errors)

    return Domain(
        name=str(meta.get("name", root.name)),
        root=root,
        entry=entry,
        facts=dict(facts),
        project_root=(root / meta.get("project_root", ".")).resolve(),
        cells=cells,
        tools=registry,
        description=str(meta.get("description", "")),
    )
