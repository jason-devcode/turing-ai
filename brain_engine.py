from __future__ import annotations

import ast
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Anchor:
    file_path: str
    symbol: str
    kind: str = "symbol"
    scope: str | None = None


@dataclass
class CellSpec:
    cell_id: str
    cell_type: str  # "pure" | "technical"
    context_text: str
    allowed_next: list[str] = field(default_factory=list)
    anchors: list[Anchor] = field(default_factory=list)
    source_path: Path | None = None


@dataclass
class ConclusionState:
    conclusion: str
    payload: dict[str, Any] = field(default_factory=dict)
    scope_guard: str = ""
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "conclusion": self.conclusion,
            "scope_guard": self.scope_guard,
            "payload": self.payload,
            "evidence": self.evidence,
        }


@dataclass
class EngineConfig:
    ollama_url: str = "http://localhost:11434/api/chat"
    model: str = "qwen2.5:3b"
    temperature: float = 0.1
    max_steps: int = 16
    max_call_depth: int = 6
    max_evidence_items: int = 4
    max_snippet_chars: int = 1600
    request_timeout_sec: int = 60
    auto_resolve_first_anchor: bool = True
    live_trace: bool = True
    verbose_json_trace: bool = False


def trace_log(msg: str, enabled: bool = True) -> None:
    if enabled:
        print(msg, file=sys.stdout, flush=True)


class RepoToolkit:
    """Herramientas de inspección de código sin depender de números de línea."""

    def __init__(self, project_root: Path, max_snippet_chars: int = 1600) -> None:
        self.project_root = project_root.resolve()
        self.max_snippet_chars = max_snippet_chars

    def _safe_path(self, rel_path: str) -> Path:
        target = (self.project_root / rel_path).resolve()
        if self.project_root not in target.parents and target != self.project_root:
            raise ValueError(f"Ruta fuera del proyecto: {rel_path}")
        return target

    def _clip(self, text: str) -> str:
        if len(text) <= self.max_snippet_chars:
            return text
        return text[: self.max_snippet_chars] + "\n... [truncado]"

    def extract_symbol(self, file_path: str, symbol: str) -> dict[str, Any]:
        path = self._safe_path(file_path)
        if not path.exists() or not path.is_file():
            return {"found": False, "error": f"file_not_found:{file_path}", "snippet": ""}

        content = path.read_text(encoding="utf-8", errors="replace")

        if path.suffix == ".py":
            snippet = self._extract_python_symbol(content, symbol)
            if snippet is not None:
                return {"found": True, "symbol": symbol, "file": file_path, "snippet": self._clip(snippet)}

        snippet = self._extract_generic_symbol(content, symbol)
        if snippet is not None:
            return {"found": True, "symbol": symbol, "file": file_path, "snippet": self._clip(snippet)}

        return {"found": False, "error": f"symbol_not_found:{symbol}", "file": file_path, "snippet": ""}

    def _extract_python_symbol(self, source: str, symbol: str) -> str | None:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return None

        lines = source.splitlines()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == symbol:
                end = node.end_lineno or node.lineno
                return "\n".join(lines[node.lineno - 1 : end])
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == symbol:
                        end = node.end_lineno or node.lineno
                        return "\n".join(lines[node.lineno - 1 : end])
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == symbol:
                end = node.end_lineno or node.lineno
                return "\n".join(lines[node.lineno - 1 : end])
        return None

    def _extract_generic_symbol(self, source: str, symbol: str) -> str | None:
        lines = source.splitlines()
        pattern = re.compile(rf"\b{re.escape(symbol)}\b")
        for idx, line in enumerate(lines):
            if pattern.search(line):
                start = max(0, idx - 1)
                end = min(len(lines), idx + 12)
                return "\n".join(lines[start:end])
        return None

    def list_symbols(self, file_path: str) -> dict[str, Any]:
        path = self._safe_path(file_path)
        if not path.exists() or not path.is_file():
            return {"found": False, "error": f"file_not_found:{file_path}", "symbols": []}

        content = path.read_text(encoding="utf-8", errors="replace")
        symbols: list[dict[str, str]] = []

        if path.suffix == ".py":
            try:
                tree = ast.parse(content)
                for node in tree.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        symbols.append({"name": node.name, "kind": "function"})
                    elif isinstance(node, ast.ClassDef):
                        symbols.append({"name": node.name, "kind": "class"})
                    elif isinstance(node, ast.Assign):
                        for t in node.targets:
                            if isinstance(t, ast.Name):
                                symbols.append({"name": t.id, "kind": "variable"})
                    elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                        symbols.append({"name": node.target.id, "kind": "variable"})
                return {"found": True, "file": file_path, "symbols": symbols}
            except SyntaxError:
                pass

        for match in re.finditer(
            r"^\s*(?:def|async def|class|fn|func|struct|enum|interface|const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)",
            content,
            re.M,
        ):
            symbols.append({"name": match.group(1), "kind": "symbol"})

        return {"found": True, "file": file_path, "symbols": symbols[:50]}

    def search_symbol(self, symbol: str, max_hits: int = 10) -> dict[str, Any]:
        pattern = re.compile(rf"\b{re.escape(symbol)}\b")
        matches: list[dict[str, str]] = []
        skip_dirs = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}

        for path in self.project_root.rglob("*"):
            if any(part in skip_dirs for part in path.parts):
                continue
            if not path.is_file() or path.stat().st_size > 512_000:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for line in text.splitlines():
                if pattern.search(line):
                    matches.append({
                        "file_path": str(path.relative_to(self.project_root)),
                        "line_preview": line.strip()[:160],
                    })
                    if len(matches) >= max_hits:
                        return {"symbol": symbol, "matches": matches}

        return {"symbol": symbol, "matches": matches}

    def grep_text(self, query: str, file_path: str | None = None, max_hits: int = 10) -> dict[str, Any]:
        hits: list[dict[str, str]] = []
        targets = (
            [self._safe_path(file_path)]
            if file_path
            else [p for p in self.project_root.rglob("*") if p.is_file() and ".git" not in p.parts]
        )
        for path in targets:
            if not path.exists() or not path.is_file() or path.stat().st_size > 512_000:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for line in text.splitlines():
                if query in line:
                    hits.append({
                        "file_path": str(path.relative_to(self.project_root)),
                        "line_preview": line.strip()[:160],
                    })
                    if len(hits) >= max_hits:
                        return {"query": query, "hits": hits}
        return {"query": query, "hits": hits}


def load_json_cells(cells_dir: Path) -> dict[str, CellSpec]:
    """Carga todas las células desde ficheros .json."""
    cells: dict[str, CellSpec] = {}

    for json_path in sorted(cells_dir.glob("*.json")):
        data = json.loads(json_path.read_text(encoding="utf-8"))
        cell_id = data["id"]
        anchors = [Anchor(**a) for a in data.get("anchors", [])]
        raw_context = data.get("context", "")
        if isinstance(raw_context, list):
            context_text = "\n".join(str(line) for line in raw_context)
        else:
            context_text = str(raw_context)

        cells[cell_id] = CellSpec(
            cell_id=cell_id,
            cell_type=data.get("type", "pure"),
            context_text=context_text.strip(),
            allowed_next=data.get("allowed_next", []),
            anchors=anchors,
            source_path=json_path,
        )

    return cells


class OllamaClient:
    def __init__(self, config: EngineConfig) -> None:
        self.config = config

    def infer_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        payload = {
            "model": self.config.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": self.config.temperature},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        req = urllib.request.Request(
            self.config.ollama_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.config.request_timeout_sec) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Error conectando a Ollama ({self.config.ollama_url}): {exc}") from exc

        content = body.get("message", {}).get("content", "").strip()
        return self._parse_json_loose(content)

    @staticmethod
    def _parse_json_loose(text: str) -> dict[str, Any]:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                return json.loads(text[start : end + 1])
            raise ValueError(f"El modelo no devolvió JSON válido: {text[:300]}")


class ConclusionCellEngine:
    def __init__(
        self,
        cells: dict[str, CellSpec],
        toolkit: RepoToolkit,
        llm: OllamaClient,
        config: EngineConfig,
    ) -> None:
        self.cells = cells
        self.toolkit = toolkit
        self.llm = llm
        self.config = config

    @staticmethod
    def _compact_state_line(state: ConclusionState, call_stack: list[str]) -> str:
        parts = [f"stack={call_stack or '[]'}"]
        if state.scope_guard:
            parts.append(f"guard={state.scope_guard!r}")
        if state.payload:
            parts.append(f"payload={json.dumps(state.payload, ensure_ascii=False)}")
        if state.evidence:
            parts.append(f"evidencia={len(state.evidence)}")
        return " | ".join(parts)

    def _print_state_snapshot(self, label: str, state: ConclusionState, call_stack: list[str]) -> None:
        if not self.config.live_trace:
            return
        if self.config.verbose_json_trace:
            snap = state.to_dict()
            snap["call_stack"] = call_stack
            trace_log(f"    [{label} JSON]\n{json.dumps(snap, ensure_ascii=False, indent=2)}", True)
            return
        trace_log(f"    • {label}: {self._compact_state_line(state, call_stack)}", True)

    def _record_evidence(self, state: ConclusionState, tool_name: str, tool_output: dict[str, Any]) -> None:
        evidence_line = f"{tool_name}: {json.dumps(tool_output, ensure_ascii=False)}"
        state.evidence = (state.evidence + [evidence_line])[-self.config.max_evidence_items :]

    def run(self, entry_cell: str, initial_state: ConclusionState) -> ConclusionState:
        current_id = entry_cell
        state = initial_state
        call_stack: list[str] = []
        called_with_evidence_count: set[tuple[str, str, int]] = set()

        trace_log(f"\n=== BrainContext | inicio en '{entry_cell}' ({self.config.model}) ===", self.config.live_trace)
        trace_log(f"    conclusión inicial: {state.conclusion}", self.config.live_trace)
        self._print_state_snapshot("estado", state, call_stack)

        for step in range(self.config.max_steps):
            if current_id not in self.cells:
                state.conclusion = f"Error: célula inexistente '{current_id}'."
                trace_log(f"\n[paso {step + 1}] {state.conclusion}", self.config.live_trace)
                return state

            cell = self.cells[current_id]
            trace_log(
                f"\n[paso {step + 1}/{self.config.max_steps}] célula '{current_id}' ({cell.cell_type})",
                self.config.live_trace,
            )
            trace_log(f"    entra: {state.conclusion}", self.config.live_trace)

            tool_output: dict[str, Any] | None = None

            if self.config.auto_resolve_first_anchor and cell.cell_type == "technical" and cell.anchors and not state.evidence:
                first_anchor = cell.anchors[0]
                trace_log(
                    f"    ancla -> resolviendo {first_anchor.symbol} en {first_anchor.file_path}",
                    self.config.live_trace,
                )
                tool_output = self.toolkit.extract_symbol(first_anchor.file_path, first_anchor.symbol)
                snippet_preview = tool_output.get("snippet") or tool_output.get("error", "")
                trace_log(f"    código -> {snippet_preview.replace(chr(10), ' / ')}", self.config.live_trace)
                self._record_evidence(state, "resolve_symbol", tool_output)

            system_prompt = self._build_system_prompt(cell, call_stack, state)
            user_prompt = self._build_user_prompt(cell, state, tool_output)

            trace_log(f"    llm -> pensando en '{current_id}'...", self.config.live_trace)
            decision = self.llm.infer_json(system_prompt, user_prompt)

            op = str(decision.get("op", "next")).strip()
            next_ref = str(decision.get("next_ref", "")).strip()
            new_conclusion = str(decision.get("conclusion", state.conclusion)).strip()
            updated_payload = decision.get("payload")
            if isinstance(updated_payload, dict):
                state.payload = updated_payload

            if op in {"resolve_symbol", "list_symbols", "search_symbol", "grep_text"}:
                tool_args = decision.get("tool_args", {})
                trace_log(f"    tool -> {op} {json.dumps(tool_args, ensure_ascii=False)}", self.config.live_trace)
                tool_output = self._run_tool(op, tool_args if isinstance(tool_args, dict) else {}, cell)
                preview = tool_output.get("snippet") or json.dumps(tool_output, ensure_ascii=False)
                trace_log(f"    resultado -> {str(preview).replace(chr(10), ' / ')}", self.config.live_trace)
                self._record_evidence(state, op, tool_output)

                followup_prompt = self._build_user_prompt(cell, state, tool_output)
                trace_log(f"    llm -> re-evaluando '{current_id}' con evidencia...", self.config.live_trace)
                decision = self.llm.infer_json(system_prompt, followup_prompt)

                op = str(decision.get("op", "next")).strip()
                next_ref = str(decision.get("next_ref", "")).strip()
                new_conclusion = str(decision.get("conclusion", state.conclusion)).strip()
                if isinstance(decision.get("payload"), dict):
                    state.payload = decision["payload"]

            state.conclusion = new_conclusion
            trace_log(f"    conclusión: {state.conclusion}", self.config.live_trace)

            # Si ya hay evidencia y el modelo deja next_ref vacío en 'next', cerramos con emit en vez de rebotar
            if op == "next" and not next_ref and state.evidence:
                trace_log("    guarda -> next_ref vacío con evidencia disponible; cerrando con emit.", self.config.live_trace)
                op = "emit"

            if op in {"emit", "halt"}:
                trace_log(f"    fin ({op})", self.config.live_trace)
                self._print_state_snapshot("estado final", state, call_stack)
                return state

            if op == "call":
                call_key = (current_id, next_ref, len(state.evidence))
                if state.evidence and call_key in called_with_evidence_count:
                    trace_log(
                        f"    guarda -> re-llamada redundante '{current_id}' -> '{next_ref}' con evidencia ya obtenida; cerrando con emit.",
                        self.config.live_trace,
                    )
                    self._print_state_snapshot("estado final", state, call_stack)
                    return state
                if len(call_stack) >= self.config.max_call_depth:
                    state.conclusion = f"{state.conclusion} [Límite de profundidad de llamadas alcanzado]"
                    trace_log(f"    límite de stack ({self.config.max_call_depth}) alcanzado", self.config.live_trace)
                    return state
                if next_ref not in self.cells:
                    state.conclusion = f"Error: subcélula '{next_ref}' no existe."
                    trace_log(f"    {state.conclusion}", self.config.live_trace)
                    return state
                called_with_evidence_count.add(call_key)
                call_stack.append(current_id)
                trace_log(f"    salto: call '{current_id}' -> '{next_ref}'", self.config.live_trace)
                self._print_state_snapshot("estado", state, call_stack)
                current_id = next_ref
                continue

            if op == "return":
                if call_stack:
                    caller = call_stack.pop()
                    trace_log(f"    salto: return '{current_id}' -> '{caller}'", self.config.live_trace)
                    self._print_state_snapshot("estado", state, call_stack)
                    current_id = caller
                    continue
                trace_log("    fin (return con stack vacío)", self.config.live_trace)
                self._print_state_snapshot("estado final", state, call_stack)
                return state

            # op == "next"
            if cell.allowed_next and next_ref not in cell.allowed_next:
                if len(cell.allowed_next) == 1:
                    fallback_next = cell.allowed_next[0]
                    trace_log(
                        f"    salto: '{next_ref}' no válido -> usando '{fallback_next}'",
                        self.config.live_trace,
                    )
                    current_id = fallback_next
                    self._print_state_snapshot("estado", state, call_stack)
                    continue
                state.conclusion = f"Transición no permitida '{next_ref}' desde '{current_id}'."
                trace_log(f"    {state.conclusion}", self.config.live_trace)
                return state

            trace_log(f"    salto: next '{current_id}' -> '{next_ref}'", self.config.live_trace)
            self._print_state_snapshot("estado", state, call_stack)
            current_id = next_ref

        state.conclusion = f"{state.conclusion} [Máximo de pasos ({self.config.max_steps}) alcanzado]"
        trace_log(f"\n[fin] {state.conclusion}", self.config.live_trace)
        return state

    def _run_tool(self, op: str, args: dict[str, Any], cell: CellSpec) -> dict[str, Any]:
        if op == "resolve_symbol":
            file_path = args.get("file_path")
            symbol = args.get("symbol")
            if (not file_path or not symbol) and cell.anchors:
                file_path = file_path or cell.anchors[0].file_path
                symbol = symbol or cell.anchors[0].symbol
            return self.toolkit.extract_symbol(str(file_path), str(symbol))

        if op == "list_symbols":
            file_path = args.get("file_path") or (cell.anchors[0].file_path if cell.anchors else "")
            return self.toolkit.list_symbols(str(file_path))

        if op == "search_symbol":
            symbol = args.get("symbol") or (cell.anchors[0].symbol if cell.anchors else "")
            return self.toolkit.search_symbol(str(symbol))

        if op == "grep_text":
            return self.toolkit.grep_text(str(args.get("query", "")), args.get("file_path"))

        return {"error": f"herramienta_desconocida:{op}"}

    def _build_system_prompt(self, cell: CellSpec, call_stack: list[str], state: ConclusionState) -> str:
        anchors_info = [
            {"file_path": a.file_path, "symbol": a.symbol, "kind": a.kind, "scope": a.scope}
            for a in cell.anchors
        ]
        tools_doc = (
            "Herramientas disponibles (solo si cell.type == 'technical'): "
            "resolve_symbol(file_path, symbol), list_symbols(file_path), search_symbol(symbol), grep_text(query, file_path)."
            if cell.cell_type == "technical"
            else "Esta célula es pura: no invoca herramientas de archivos."
        )
        return (
            "Eres un nodo de inferencia en una red de células basada en conclusiones (estilo silogismo).\n"
            "Combina TU CONTEXTO LOCAL (premisa mayor) con la CONCLUSIÓN ENTRANTE (premisa menor) "
            "para producir una NUEVA CONCLUSIÓN operativa y concisa que reemplace el historial innecesario.\n"
            "Usa solo un ID de 'Transiciones permitidas' en 'next_ref' cuando 'op' sea 'next' o 'call'; "
            "en caso contrario deja 'next_ref' como \"\".\n"
            "Responde ÚNICAMENTE con un objeto JSON válido con estas claves:\n"
            '{"conclusion": "...", "payload": {...}, "op": "next|call|return|resolve_symbol|list_symbols|search_symbol|grep_text|emit|halt", '
            '"next_ref": "", "tool_args": {...}}\n\n'
            f"ID de célula actual: {cell.cell_id}\n"
            f"Tipo de célula: {cell.cell_type}\n"
            f"Transiciones permitidas (para next/call): {cell.allowed_next}\n"
            f"Anclas declaradas: {json.dumps(anchors_info, ensure_ascii=False)}\n"
            f"Stack de retorno actual: {call_stack}\n"
            f"Evidencia ya obtenida en esta ejecución: {bool(state.evidence)}\n"
            f"{tools_doc}\n\n"
            f"CONTEXTO LOCAL DE LA CÉLULA:\n{cell.context_text}"
        )

    @staticmethod
    def _build_user_prompt(cell: CellSpec, state: ConclusionState, tool_output: dict[str, Any] | None) -> str:
        data: dict[str, Any] = {
            "incoming_conclusion": state.conclusion,
            "scope_guard": state.scope_guard,
            "payload": state.payload,
            "recent_evidence": state.evidence,
        }
        if tool_output is not None:
            data["tool_result"] = tool_output
        return json.dumps(data, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    base_dir = Path(__file__).parent
    cells_dir = base_dir / "cells"
    cells_dir.mkdir(exist_ok=True)

    regla_json = cells_dir / "regla_limite.json"
    regla_json.write_text(
        json.dumps(
            {
                "id": "regla_limite",
                "type": "pure",
                "allowed_next": ["check_config"],
                "context": [
                    "La regla del sistema exige que MAX_RETRIES sea exactamente 3.",
                    "Si 'recent_evidence' está vacío ([]), formula la regla esperada y usa op='call' con next_ref='check_config'.",
                    "Si 'recent_evidence' NO está vacío, mantén en tu conclusión el valor real y el esperado (3), indica si cumple o no, y usa op='emit' con next_ref=''.",
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    check_json = cells_dir / "check_config.json"
    if not check_json.exists():
        check_json.write_text(
            json.dumps(
                {
                    "id": "check_config",
                    "type": "technical",
                    "allowed_next": [],
                    "anchors": [
                        {"file_path": "config.py", "symbol": "MAX_RETRIES", "kind": "variable"}
                    ],
                    "context": [
                        "Compara el valor numérico actual del símbolo en código contra el valor exigido en incoming_conclusion.",
                        "Emite una conclusión técnica clara indicando si cumple o no (y los valores real vs esperado).",
                        "Devuelve el control a la célula llamadora usando op='return' y next_ref=''.",
                    ],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    cfg_py = base_dir / "config.py"
    if not cfg_py.exists():
        cfg_py.write_text("MAX_RETRIES = 5\nTIMEOUT_SEC = 10\n", encoding="utf-8")

    config = EngineConfig(
        model="qwen2.5:3b",
        live_trace=True,
        verbose_json_trace=False,
    )
    toolkit = RepoToolkit(project_root=base_dir, max_snippet_chars=config.max_snippet_chars)
    llm = OllamaClient(config)
    cells = load_json_cells(cells_dir)
    engine = ConclusionCellEngine(cells, toolkit, llm, config)

    result = engine.run(
        entry_cell="regla_limite",
        initial_state=ConclusionState(
            conclusion="Verificar configuración de reintentos en el proyecto.",
            scope_guard="No modificar otros parámetros de configuración.",
            payload={"target_symbol": "MAX_RETRIES"},
        ),
    )
    print("\n=== CONCLUSIÓN FINAL ===", flush=True)
    print(result.conclusion, flush=True)
