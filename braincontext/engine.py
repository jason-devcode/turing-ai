"""Motor de ejecución de la red de células (ADR 0002, 0003, 0004, 0006, 0008, 0009).

Cada célula se ejecuta en este orden:
    sense -> llm -> checks -> writes -> act -> foreach -> loop -> conclusion -> edges -> summary
Las decisiones (checks, condiciones, iteración, terminación) las toma siempre el motor.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from .expr import ExprError, MissingFact, evaluate, format_value, render_template, render_value
from .llm import LlmCache, LLMClient, collect_inputs, interpret
from .spec import CellSpec, Domain, SenseSpec
from .tools import ToolContext, ToolError

_NO_VALUE = object()


@dataclass
class EngineConfig:
    max_fires: int = 2000
    max_depth: int = 32
    live_trace: bool = False
    trace_value_chars: int = 160
    trace_kinds: frozenset[str] | None = None  # si se indica, la traza en vivo solo muestra estos tipos de evento


@dataclass
class Conclusion:
    cell: str
    kind: str  # "conclusion" | "summary"
    text: str


@dataclass
class RunResult:
    facts: dict[str, Any]
    conclusions: list[Conclusion]
    fired: list[str]
    trace: list[dict[str, Any]]
    errors: list[str] = field(default_factory=list)

    def report(self) -> str:
        return "\n".join(f"[{c.cell}] {c.text}" for c in self.conclusions)

    def to_dict(self) -> dict[str, Any]:
        return {
            "facts": self.facts,
            "conclusions": [c.__dict__ for c in self.conclusions],
            "fired": self.fired,
            "errors": self.errors,
            "trace": self.trace,
        }


class Engine:
    def __init__(
        self,
        domain: Domain,
        llm: LLMClient | None = None,
        cache: LlmCache | None = None,
        config: EngineConfig | None = None,
        llms: dict[str, LLMClient] | None = None,
    ) -> None:
        self.domain = domain
        self.llm = llm
        self.llms = dict(llms or {})  # rol -> cliente (ADR 0013); sin rol se usa self.llm
        self.cache = cache or LlmCache(None)
        self.config = config or EngineConfig()
        self.ctx = ToolContext(domain.project_root)

    # --- API ---------------------------------------------------------------

    def run(self, facts: dict[str, Any] | None = None, entry: str | None = None) -> RunResult:
        self._facts: dict[str, Any] = {}
        self._conclusions: list[Conclusion] = []
        self._fired: list[str] = []
        self._disparos_llm: dict[str, int] = {}  # ADR 0038: disparos con LLM por célula (variante de cada reintento)
        self._trace: list[dict[str, Any]] = []
        self._errors: list[str] = []
        self._scopes: list[set[str]] = [set()]  # ADR 0006: una célula se dispara una vez por ámbito
        self._active: list[str] = []  # pila de células en ejecución (evita ciclos)
        for key, value in {**self.domain.facts, **(facts or {})}.items():
            self._store(key, value)
        self._fire(entry or self.domain.entry, depth=0, parent=None)
        return RunResult(dict(self._facts), list(self._conclusions), list(self._fired), list(self._trace), list(self._errors))

    # --- Estado ----------------------------------------------------------------

    def _store(self, key: str, value: Any) -> None:
        """Guarda un fact; los objetos se aplanan en clave.campo (ADR 0009)."""
        prefix = key + "."
        for existing in [k for k in self._facts if k.startswith(prefix)]:
            del self._facts[existing]
        self._facts[key] = value
        if isinstance(value, dict):
            for k, v in value.items():
                if isinstance(k, str):
                    self._store(f"{key}.{k}", v)

    def _set(self, cell: str, depth: int, key: str, value: Any, origin: str) -> None:
        self._store(key, value)
        self._event(cell, "fact", depth, key=key, value=value, origin=origin)

    # --- Traza -------------------------------------------------------------------

    def _event(self, cell: str, kind: str, depth: int, **data: Any) -> None:
        self._trace.append({"cell": cell, "kind": kind, **data})
        if self.config.live_trace and (self.config.trace_kinds is None or kind in self.config.trace_kinds):
            limit = self.config.trace_value_chars
            parts = []
            for k, v in data.items():
                text = v if isinstance(v, str) else format_value(v)
                text = text.replace("\n", "⏎")
                parts.append(f"{k}={text[:limit] + '…' if len(text) > limit else text}")
            print(f"{'  ' * depth}[{cell}] {kind} {' '.join(parts)}".rstrip(), flush=True)

    def _error(self, cell: str, depth: int, msg: str) -> None:
        self._errors.append(f"{cell}: {msg}")
        self._event(cell, "error", depth, message=msg)

    # --- Disparo ---------------------------------------------------------------

    def _fire(self, cell_id: str, depth: int, parent: str | None) -> None:
        if cell_id in self._active:
            self._event(cell_id, "skip", depth, reason="ciclo: la célula ya está en ejecución", parent=parent)
            return
        if cell_id in self._scopes[-1]:
            self._event(cell_id, "skip", depth, reason="ya disparada en este ámbito", parent=parent)
            return
        if depth > self.config.max_depth:
            self._error(cell_id, depth, f"profundidad máxima ({self.config.max_depth}) superada")
            return
        if len(self._fired) >= self.config.max_fires:
            self._error(cell_id, depth, f"número máximo de disparos ({self.config.max_fires}) alcanzado")
            return

        cell = self.domain.cells[cell_id]
        self._scopes[-1].add(cell_id)
        self._fired.append(cell_id)
        self._active.append(cell_id)
        self._event(cell_id, "fire", depth, parent=parent)
        try:
            self._tool_calls(cell, depth, cell.sense, "sense")
            self._interpret(cell, depth)
            self._checks(cell, depth)
            self._writes(cell, depth)
            self._tool_calls(cell, depth, cell.act, "act")
            self._foreach(cell, depth)
            self._loop(cell, depth)
            self._emit(cell, depth, cell.conclusion, "conclusion")
            self._edges(cell, depth)
            self._emit(cell, depth, cell.summary, "summary")
        finally:
            self._active.pop()

    def _in_new_scope(self, body: str, depth: int, parent: str) -> None:
        self._scopes.append(set())
        try:
            self._fire(body, depth + 1, parent=parent)
        finally:
            self._scopes.pop()

    # --- Capas ---------------------------------------------------------------

    def _tool_calls(self, cell: CellSpec, depth: int, calls: list[SenseSpec], section: str) -> None:
        for s in calls:
            if s.when is not None and not self._condition(cell, depth, s.when, f"{section} {s.tool}"):
                self._event(cell.id, "skip", depth, tool=s.tool, reason=f"when: {s.when}")
                continue
            try:
                args = render_value(s.args, self._facts)
                value = self.domain.tools.call(s.tool, self.ctx, args)
            except (ToolError, ExprError) as exc:
                self._error(cell.id, depth, f"{section} {s.tool}: {exc}")
                value = None
            self._set(cell.id, depth, s.as_key, value, f"{section}:{s.tool}")

    def _interpret(self, cell: CellSpec, depth: int) -> None:
        if cell.llm is None:
            return
        keys = [f"{cell.id}.{prop}" for prop in cell.llm.output]
        client = self.llms.get(cell.llm.role) if cell.llm.role else None
        client = client or self.llm
        if client is None:
            self._error(cell.id, depth, "la célula requiere LLM y el motor no tiene cliente configurado")
            for key in keys:
                self._set(cell.id, depth, key, None, "llm:sin_cliente")
            return
        # ADR 0038: volver a disparar la célula ante la misma situación (las mismas entradas, salvo la realimentación:
        # el error anterior y lo descartado) es un reintento: variante > 0, explora.
        situacion = json.dumps({k: v for k, v in collect_inputs(cell.llm.inputs, self._facts).items()
                                if "error" not in k and "descartados" not in k}, sort_keys=True, default=str)
        clave = f"{cell.id}:{hashlib.sha256(situacion.encode('utf-8')).hexdigest()}"
        disparo = self._disparos_llm.get(clave, 0)
        self._disparos_llm[clave] = disparo + cell.llm.candidatos
        result = interpret(cell.id, cell.llm, self._facts, client, self.cache, variante=disparo)
        candidatos = [result.output] if result.output is not None else []
        for extra in range(1, cell.llm.candidatos):
            otro = interpret(cell.id, cell.llm, self._facts, client, self.cache, variante=disparo + extra)
            if otro.output is not None:
                candidatos.append(otro.output)
            if result.output is None and otro.output is not None:
                result = otro
        if cell.llm.candidatos > 1:
            self._set(cell.id, depth, f"{cell.id}.candidatos", candidatos, "llm:candidatos")
        uso = result.uso if result.source in ("llm", "error") else {}
        self._event(cell.id, "llm", depth, source=result.source, attempts=result.attempts, model=client.model, role=cell.llm.role,
                    variante=disparo, candidatos=len(candidatos), **uso)
        if result.output is None:
            self._error(cell.id, depth, f"respuesta LLM inválida tras {result.attempts} intentos: {result.errors}")
            self._set(cell.id, depth, f"{cell.id}.llm_error", result.errors, "llm")
            for key in keys:
                self._set(cell.id, depth, key, None, "llm:error")
            return
        if f"{cell.id}.llm_error" in self._facts:
            self._store(f"{cell.id}.llm_error", None)
        for prop in cell.llm.output:
            self._set(cell.id, depth, f"{cell.id}.{prop}", result.output.get(prop), f"llm:{result.source}")

    def _checks(self, cell: CellSpec, depth: int) -> None:
        for check in cell.checks:
            if check.expr is not None:
                try:
                    value: Any = bool(evaluate(check.expr, self._facts))
                except MissingFact as exc:
                    self._event(cell.id, "missing", depth, check=check.id, key=exc.key)
                    value = None
                except ExprError as exc:
                    self._error(cell.id, depth, f"check {check.id}: {exc}")
                    value = None
                self._set(cell.id, depth, check.as_key, value, f"check:{check.expr}")
                continue

            score = 0.0
            for term in check.score or []:
                if self._condition(cell, depth, term.when, f"score {check.id}"):
                    score += term.weight
            score = round(score, 6)
            self._set(cell.id, depth, check.as_key, score >= (check.threshold or 0), f"heuristic>={check.threshold}")
            self._set(cell.id, depth, f"{check.as_key}.score", score, "heuristic")

    def _writes(self, cell: CellSpec, depth: int) -> None:
        for key, source in cell.writes.items():
            try:
                value = evaluate(source, self._facts)
            except MissingFact as exc:
                self._event(cell.id, "missing", depth, write=key, key=exc.key)
                value = None
            except ExprError as exc:
                self._error(cell.id, depth, f"writes {key}: {exc}")
                value = None
            self._set(cell.id, depth, key, value, f"write:{source}")

    def _foreach(self, cell: CellSpec, depth: int) -> None:
        spec = cell.foreach
        if spec is None:
            return
        try:
            items = evaluate(spec.in_expr, self._facts)
        except ExprError as exc:  # incluye MissingFact
            self._error(cell.id, depth, f"foreach.in: {exc}")
            items = []
        if not isinstance(items, list):
            self._error(cell.id, depth, f"foreach.in debe dar una lista; dio {type(items).__name__}")
            items = []
        if len(items) > spec.max_items:
            self._error(cell.id, depth, f"foreach: {len(items)} elementos, se procesan los primeros {spec.max_items}")
            items = items[: spec.max_items]
        for index, item in enumerate(items):
            self._set(cell.id, depth, spec.as_key, item, "foreach")
            self._store(f"{spec.as_key}.index", index)
            self._in_new_scope(spec.body, depth, cell.id)
        self._set(cell.id, depth, f"{cell.id}.foreach", {"total": len(items)}, "foreach")

    def _loop(self, cell: CellSpec, depth: int) -> None:
        spec = cell.loop
        if spec is None:
            return
        last: Any = _NO_VALUE
        unchanged = 0
        finished = stuck = False
        iteration = 0
        for iteration in range(1, spec.max_iter + 1):
            self._set(cell.id, depth, f"{cell.id}.iter", iteration, "loop")
            self._in_new_scope(spec.body, depth, cell.id)
            if self._condition(cell, depth, spec.until, "loop.until"):
                finished = True
                break
            if spec.progress is not None:
                try:
                    value = evaluate(spec.progress, self._facts)
                except ExprError:
                    value = None
                unchanged = unchanged + 1 if (last is not _NO_VALUE and value == last) else 0
                last = value
                if unchanged >= spec.patience:
                    stuck = True
                    self._event(cell.id, "stuck", depth, iteration=iteration, progress=value)
                    break
        result = {
            "iteraciones": iteration,
            "terminado": finished,
            "atasco": stuck,
            "agotado": not finished and not stuck,
        }
        self._set(cell.id, depth, f"{cell.id}.loop", result, "loop")

    def _emit(self, cell: CellSpec, depth: int, template: str | None, kind: str) -> None:
        if template is None:
            return
        try:
            text, missing = render_template(template, self._facts)
        except ExprError as exc:
            self._error(cell.id, depth, f"{kind}: {exc}")
            return
        if missing:
            self._event(cell.id, "missing", depth, template=kind, keys=missing)
        self._conclusions.append(Conclusion(cell.id, kind, text))
        self._event(cell.id, kind, depth, text=text)

    def _condition(self, cell: CellSpec, depth: int, source: str | None, label: str) -> bool:
        if source is None:
            return True
        try:
            return bool(evaluate(source, self._facts))
        except MissingFact as exc:
            self._event(cell.id, "missing", depth, condition=label, key=exc.key)
            return False
        except ExprError as exc:
            self._error(cell.id, depth, f"{label}: {exc}")
            return False

    def _edges(self, cell: CellSpec, depth: int) -> None:
        # Las condiciones se evalúan justo antes de cada disparo y en el orden declarado,
        # así una rama ve los facts que dejaron sus hermanas anteriores.
        for edge in cell.edges:
            taken = self._condition(cell, depth, edge.when, f"edge->{edge.next}")
            self._event(cell.id, "edge", depth, to=edge.next, when=edge.when or "siempre", taken=taken)
            if taken:
                self._fire(edge.next, depth + 1, parent=cell.id)
                if cell.edge_mode == "first":
                    break


def dumps_result(result: RunResult) -> str:
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=2, default=str)
