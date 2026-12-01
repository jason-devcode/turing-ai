"""Motor de ejecución de la red de células (ADR 0002, 0003, 0004).

Cada célula se ejecuta en este orden: sense -> llm -> checks -> writes -> conclusion -> edges -> summary.
Las decisiones (checks, condiciones de aristas, terminación) las toma siempre el motor.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .expr import ExprError, MissingFact, evaluate, format_value, render_template, render_value
from .llm import LlmCache, LLMClient, interpret
from .spec import CellSpec, Domain
from .tools import ToolContext, ToolError


@dataclass
class EngineConfig:
    max_fires: int = 64
    max_depth: int = 16
    live_trace: bool = False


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
    ) -> None:
        self.domain = domain
        self.llm = llm
        self.cache = cache or LlmCache(None)
        self.config = config or EngineConfig()
        self.ctx = ToolContext(domain.project_root)

    # --- API ---------------------------------------------------------------

    def run(self, facts: dict[str, Any] | None = None, entry: str | None = None) -> RunResult:
        self._facts: dict[str, Any] = {**self.domain.facts, **(facts or {})}
        self._conclusions: list[Conclusion] = []
        self._fired: list[str] = []
        self._trace: list[dict[str, Any]] = []
        self._errors: list[str] = []
        self._fire(entry or self.domain.entry, depth=0, parent=None)
        return RunResult(dict(self._facts), list(self._conclusions), list(self._fired), list(self._trace), list(self._errors))

    # --- Internos ------------------------------------------------------------

    def _event(self, cell: str, kind: str, depth: int, **data: Any) -> None:
        event = {"cell": cell, "kind": kind, **data}
        self._trace.append(event)
        if self.config.live_trace:
            indent = "  " * depth
            detail = " ".join(f"{k}={format_value(v) if not isinstance(v, str) else v}" for k, v in data.items())
            print(f"{indent}[{cell}] {kind} {detail}".rstrip(), flush=True)

    def _error(self, cell: str, depth: int, msg: str) -> None:
        self._errors.append(f"{cell}: {msg}")
        self._event(cell, "error", depth, message=msg)

    def _set(self, cell: str, depth: int, key: str, value: Any, origin: str) -> None:
        self._facts[key] = value
        self._event(cell, "fact", depth, key=key, value=value, origin=origin)

    def _fire(self, cell_id: str, depth: int, parent: str | None) -> None:
        if cell_id in self._fired:
            self._event(cell_id, "skip", depth, reason="ya disparada en esta ejecución", parent=parent)
            return
        if depth > self.config.max_depth:
            self._error(cell_id, depth, f"profundidad máxima ({self.config.max_depth}) superada")
            return
        if len(self._fired) >= self.config.max_fires:
            self._error(cell_id, depth, f"número máximo de disparos ({self.config.max_fires}) alcanzado")
            return

        cell = self.domain.cells[cell_id]
        self._fired.append(cell_id)
        self._event(cell_id, "fire", depth, parent=parent)

        self._sense(cell, depth)
        self._interpret(cell, depth)
        self._checks(cell, depth)
        self._writes(cell, depth)
        self._emit(cell, depth, cell.conclusion, "conclusion")
        self._edges(cell, depth)
        self._emit(cell, depth, cell.summary, "summary")

    def _sense(self, cell: CellSpec, depth: int) -> None:
        for s in cell.sense:
            try:
                args = render_value(s.args, self._facts)
                value = self.domain.tools.call(s.tool, self.ctx, args)
            except (ToolError, ExprError) as exc:
                self._error(cell.id, depth, f"sense {s.tool}: {exc}")
                value = None
            self._set(cell.id, depth, s.as_key, value, f"sense:{s.tool}")

    def _interpret(self, cell: CellSpec, depth: int) -> None:
        if cell.llm is None:
            return
        keys = [f"{cell.id}.{prop}" for prop in cell.llm.output]
        if self.llm is None:
            self._error(cell.id, depth, "la célula requiere LLM y el motor no tiene cliente configurado")
            for key in keys:
                self._set(cell.id, depth, key, None, "llm:sin_cliente")
            return
        result = interpret(cell.id, cell.llm, self._facts, self.llm, self.cache)
        self._event(cell.id, "llm", depth, source=result.source, attempts=result.attempts)
        if result.output is None:
            self._error(cell.id, depth, f"respuesta LLM inválida tras {result.attempts} intentos: {result.errors}")
            self._set(cell.id, depth, f"{cell.id}.llm_error", result.errors, "llm")
            for key in keys:
                self._set(cell.id, depth, key, None, "llm:error")
            return
        for prop in cell.llm.output:
            self._set(cell.id, depth, f"{cell.id}.{prop}", result.output[prop], f"llm:{result.source}")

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
            self._set(cell.id, depth, f"{check.as_key}.score", score, "heuristic")
            self._set(cell.id, depth, check.as_key, score >= (check.threshold or 0), f"heuristic>={check.threshold}")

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
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=2)
