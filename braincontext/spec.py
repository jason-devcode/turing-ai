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
    """Una llamada a herramienta. Se usa en `sense` (percibir) y en `act` (actuar)."""

    tool: str
    args: dict[str, Any]
    as_key: str
    when: str | None = None


@dataclass(frozen=True)
class LlmSpec:
    instructions: str
    inputs: list[str]
    output: dict[str, dict[str, Any]]
    max_retries: int = 2
    rules: list[str] = field(default_factory=list)
    role: str | None = None  # rol de modelo (ADR 0013)
    explorar: float | None = None  # ADR 0038: temperatura de los reintentos y de los candidatos extra
    candidatos: int = 1  # ADR 0038: respuestas que se piden (la primera a temperatura 0)


@dataclass(frozen=True)
class ForeachSpec:
    in_expr: str
    as_key: str
    body: str
    max_items: int = 100


@dataclass(frozen=True)
class LoopSpec:
    body: str
    until: str
    max_iter: int = 5
    progress: str | None = None
    patience: int = 1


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
    act: list[SenseSpec] = field(default_factory=list)
    foreach: ForeachSpec | None = None
    loop: LoopSpec | None = None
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
    permissions: dict[str, bool] = field(default_factory=dict)
    model: str | None = None
    models: dict[str, str] = field(default_factory=dict)  # rol -> modelo (ADR 0013)
    max_tokens: dict[str, int] = field(default_factory=dict)  # rol -> longitud máxima de respuesta (ADR 0015)
    contexto: dict[str, int] = field(default_factory=dict)  # rol -> ventana de contexto en tokens (H026)

    @property
    def uses_llm(self) -> bool:
        return any(c.llm is not None for c in self.cells.values())


_CELL_KEYS = {
    "id", "description", "sense", "llm", "checks", "writes", "act", "foreach", "loop", "conclusion", "edges", "summary",
}
_DOMAIN_KEYS = {"name", "description", "entry", "facts", "project_root", "permissions", "model", "models", "max_tokens", "contexto"}
_PERMISSIONS = {"write", "exec"}
_JSON_TYPES = {"string", "number", "integer", "boolean", "array", "object", "null"}
_SCHEMA_KEYS = {"type", "enum", "enum_from", "opcional", "minimum", "maximum", "items", "description", "properties", "required", "minItems", "maxItems", "language"}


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


def _parse_tool_calls(items: Any, where: str, c: _Collector) -> list[SenseSpec]:
    calls: list[SenseSpec] = []
    if not isinstance(items, list):
        c.add(where, "debe ser una lista")
        return calls
    for i, item in enumerate(items):
        w = f"{where}[{i}]"
        if not isinstance(item, dict) or not isinstance(item.get("tool"), str) or not isinstance(item.get("as"), str):
            c.add(w, "requiere 'tool' y 'as'")
            continue
        unknown = set(item) - {"tool", "args", "as", "when"}
        if unknown:
            c.add(w, f"claves desconocidas {sorted(unknown)}")
        args = item.get("args", {})
        if not isinstance(args, dict):
            c.add(w, "'args' debe ser un objeto")
            continue
        for t in value_templates(args):
            c.template(f"{w}.args", t)
        if "when" in item:
            c.expr(f"{w}.when", item["when"])
        calls.append(SenseSpec(item["tool"], args, item["as"], item.get("when")))
    return calls


def _check_schema(where: str, schema: Any, c: _Collector) -> None:
    if not isinstance(schema, dict):
        c.add(where, "debe ser un objeto de esquema")
        return
    extra = set(schema) - _SCHEMA_KEYS
    if extra:
        c.add(where, f"claves de esquema no soportadas {sorted(extra)}")
    types = schema.get("type")
    types_list = types if isinstance(types, list) else [types]
    if "enum_from" in schema and not isinstance(schema["enum_from"], str):
        c.add(where, "'enum_from' debe ser la clave de un fact con la lista de opciones")
    if "enum" not in schema and "enum_from" not in schema and not all(t in _JSON_TYPES for t in types_list):
        c.add(where, f"'type' debe ser uno de {sorted(_JSON_TYPES)} (o usar 'enum')")
    if "items" in schema:
        _check_schema(f"{where}.items", schema["items"], c)
    for prop, sub in (schema.get("properties") or {}).items():
        _check_schema(f"{where}.{prop}", sub, c)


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

    sense = _parse_tool_calls(data.get("sense", []), f"{where} sense", c)
    act = _parse_tool_calls(data.get("act", []), f"{where} act", c)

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
                codigos = [p for p, sch in output.items() if isinstance(sch, dict) and sch.get("type") == "code"]
                if len(codigos) > 1:
                    c.add(w, f"como máximo un campo de tipo 'code' (hay {codigos})")
                for prop, schema in output.items():
                    if prop in codigos:  # ADR 0031: el código viaja como texto (bloque ```), no dentro de JSON
                        extra = set(schema) - {"type", "language", "description"}
                        if extra:
                            c.add(f"{w}.output.{prop}", f"claves no soportadas en un campo 'code': {sorted(extra)}")
                        continue
                    _check_schema(f"{w}.output.{prop}", schema, c)
            rules = raw.get("rules", [])
            if not isinstance(rules, list) or not all(isinstance(r, str) for r in rules):
                c.add(w, "'rules' debe ser una lista de textos")
            explorar = raw.get("explorar")
            if explorar is not None and not (isinstance(explorar, (int, float)) and not isinstance(explorar, bool) and 0 < explorar <= 2):
                c.add(w, "'explorar' debe ser una temperatura entre 0 y 2")
            candidatos = raw.get("candidatos", 1)
            if not (isinstance(candidatos, int) and not isinstance(candidatos, bool) and 1 <= candidatos <= 5):
                c.add(w, "'candidatos' debe ser un entero entre 1 y 5")
            if isinstance(candidatos, int) and candidatos > 1 and explorar is None:
                c.add(w, "'candidatos' > 1 necesita 'explorar' (la temperatura de los candidatos extra)")
            unknown_llm = set(raw) - {"instructions", "inputs", "output", "max_retries", "rules", "role", "explorar", "candidatos"}
            if unknown_llm:
                c.add(w, f"claves desconocidas {sorted(unknown_llm)}")
            if len(c.errors) == errors_before:
                role = raw.get("role")
                if role is not None and not isinstance(role, str):
                    c.add(w, "'role' debe ser el nombre de un rol de modelo")
                    role = None
                llm = LlmSpec(instructions, inputs, output, int(raw.get("max_retries", 2)), list(rules), role,  # type: ignore[arg-type]
                              float(explorar) if isinstance(explorar, (int, float)) else None,
                              candidatos if isinstance(candidatos, int) and not isinstance(candidatos, bool) else 1)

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

    foreach: ForeachSpec | None = None
    if "foreach" in data:
        raw = data["foreach"]
        w = f"{where} foreach"
        if not isinstance(raw, dict) or not all(isinstance(raw.get(k), str) for k in ("in", "as", "body")):
            c.add(w, "requiere 'in' (expresión), 'as' (clave) y 'body' (id de célula)")
        else:
            unknown_fe = set(raw) - {"in", "as", "body", "max_items"}
            if unknown_fe:
                c.add(w, f"claves desconocidas {sorted(unknown_fe)}")
            c.expr(f"{w}.in", raw["in"])
            foreach = ForeachSpec(raw["in"], raw["as"], raw["body"], int(raw.get("max_items", 100)))

    loop: LoopSpec | None = None
    if "loop" in data:
        raw = data["loop"]
        w = f"{where} loop"
        if not isinstance(raw, dict) or not isinstance(raw.get("body"), str) or not isinstance(raw.get("until"), str):
            c.add(w, "requiere 'body' (id de célula) y 'until' (expresión)")
        else:
            unknown_lp = set(raw) - {"body", "until", "max_iter", "progress", "patience"}
            if unknown_lp:
                c.add(w, f"claves desconocidas {sorted(unknown_lp)}")
            c.expr(f"{w}.until", raw["until"])
            if "progress" in raw:
                c.expr(f"{w}.progress", raw["progress"])
            max_iter = raw.get("max_iter", 5)
            if not isinstance(max_iter, int) or max_iter < 1:
                c.add(w, "'max_iter' debe ser un entero >= 1")
                max_iter = 1
            loop = LoopSpec(raw["body"], raw["until"], max_iter, raw.get("progress"), int(raw.get("patience", 1)))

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
        act=act,
        foreach=foreach,
        loop=loop,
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
    try:
        register(registry)
    except Exception as exc:  # p. ej. una dependencia obligatoria que falta (ADR 0029)
        c.add("tools.py", f"{type(exc).__name__}: {exc}")


def load_domain(domain_dir: str | Path, project_root: str | Path | None = None) -> Domain:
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
    models = meta.get("models", {})
    if not isinstance(models, dict) or not all(isinstance(k, str) and isinstance(v, str) and v for k, v in models.items()):
        c.add("domain.json", "'models' debe ser un objeto {rol: nombre_de_modelo}")
        models = {}
    max_tokens = meta.get("max_tokens", {})
    if not isinstance(max_tokens, dict) or not all(isinstance(v, int) and v > 0 for v in max_tokens.values()):
        c.add("domain.json", "'max_tokens' debe ser un objeto {rol: entero > 0}")
        max_tokens = {}
    for role in max_tokens:
        if role not in models:
            c.add("domain.json", f"max_tokens: el rol '{role}' no está en 'models'")
    contexto = meta.get("contexto", {})  # H026: ventana de contexto por rol (num_ctx de Ollama)
    if not isinstance(contexto, dict) or not all(isinstance(v, int) and v >= 2048 for v in contexto.values()):
        c.add("domain.json", "'contexto' debe ser un objeto {rol: entero >= 2048} (tokens de la ventana)")
        contexto = {}
    for role in contexto:
        if role not in models:
            c.add("domain.json", f"contexto: el rol '{role}' no está en 'models'")
    permissions = meta.get("permissions", {})
    if not isinstance(permissions, dict) or set(permissions) - _PERMISSIONS or not all(isinstance(v, bool) for v in permissions.values()):
        c.add("domain.json", f"'permissions' debe ser un objeto con claves {sorted(_PERMISSIONS)} y valores true/false")
        permissions = {}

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
        where = f"{cell.source.name} ({cell.id})"  # type: ignore[union-attr]
        for edge in cell.edges:
            if edge.next not in cells:
                c.add(where, f"arista hacia célula inexistente '{edge.next}'")
        if cell.llm is not None and cell.llm.role is not None and cell.llm.role not in models:
            c.add(where, f"llm.role '{cell.llm.role}' no está en 'models' de domain.json ({sorted(models)})")
        for label, body in (("foreach", cell.foreach), ("loop", cell.loop)):
            if body is not None:
                if body.body not in cells:
                    c.add(where, f"{label}.body apunta a una célula inexistente '{body.body}'")
                elif body.body == cell.id:
                    c.add(where, f"{label}.body no puede ser la propia célula")
        for section, calls in (("sense", cell.sense), ("act", cell.act)):
            for s in calls:
                if s.tool not in registry:
                    c.add(where, f"{section}: herramienta no registrada '{s.tool}'; disponibles: {registry.names()}")
                    continue
                effect = registry.effect_of(s.tool)
                if effect is not None and not permissions.get(effect, False):
                    c.add(where, f"{section}: '{s.tool}' requiere el permiso '{effect}' en domain.json (permissions)")

    if c.errors:
        raise SpecError(c.errors)

    return Domain(
        name=str(meta.get("name", root.name)),
        root=root,
        entry=entry,
        facts=dict(facts),
        project_root=Path(project_root).resolve() if project_root is not None else (root / meta.get("project_root", ".")).resolve(),
        cells=cells,
        tools=registry,
        description=str(meta.get("description", "")),
        permissions={k: bool(v) for k, v in permissions.items()},
        model=meta.get("model"),
        models=dict(models),
        max_tokens=dict(max_tokens),
        contexto=dict(contexto),
    )
