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
    # Veredictos de las subcélulas que retornan a la célula raíz (cell_id -> conclusión).
    # Se acumulan en vez de sobrescribirse, para que ninguna regla se pierda.
    findings: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "conclusion": self.conclusion,
            "scope_guard": self.scope_guard,
            "payload": self.payload,
            "evidence": self.evidence,
            "findings": self.findings,
        }


@dataclass
class TurnDraft:
    conclusion: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    op: str = ""
    next_ref: str = ""
    tool_args: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "conclusion": self.conclusion,
            "payload": self.payload,
            "op": self.op,
            "next_ref": self.next_ref,
            "tool_args": self.tool_args,
        }


@dataclass
class EngineConfig:
    ollama_url: str = "http://localhost:11434/api/chat"
    model: str = "qwen2.5:7b"
    temperature: float = 0.0
    seed: int | None = 42
    max_steps: int = 16
    max_builder_iters: int = 4
    max_call_depth: int = 6
    max_evidence_items: int = 6
    max_snippet_chars: int = 1600
    request_timeout_sec: int = 120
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
                        symbols.append({"name": t.id if (t := node.target) else "", "kind": "variable"})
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
    if not cells_dir.exists() or not cells_dir.is_dir():
        return cells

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
        options: dict[str, Any] = {"temperature": self.config.temperature}
        if self.config.seed is not None:
            options["seed"] = self.config.seed
        payload = {
            "model": self.config.model,
            "stream": False,
            "format": "json",
            "options": options,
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
    VALID_OPS = {
        "next",
        "call",
        "return",
        "resolve_symbol",
        "list_symbols",
        "search_symbol",
        "grep_text",
        "emit",
        "halt",
    }

    RULE_SYMBOL_HINTS: dict[str, str] = {
        "regla_retries": "MAX_RETRIES",
        "regla_timeout": "TIMEOUT_SEC",
    }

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
    def _merge_dict(target: dict[str, Any], candidate: Any) -> None:
        if not isinstance(candidate, dict):
            return
        for key, value in candidate.items():
            if value is not None and value != "":
                target[key] = value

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

    def _already_resolved_symbol(self, state: ConclusionState, symbol: str) -> bool:
        marker = f'"symbol": "{symbol}"'
        return any(marker in item and '"found": true' in item.lower() for item in state.evidence)

    @staticmethod
    def _extract_audited_symbols(state: ConclusionState) -> list[str]:
        found: list[str] = []
        for item in state.evidence:
            for match in re.findall(r'"symbol"\s*:\s*"([^"]+)"', item):
                if match not in found:
                    found.append(match)
        return found

    def _validate_draft(self, cell: CellSpec, draft: TurnDraft, call_stack: list[str]) -> list[str]:
        missing: list[str] = []
        if not draft.conclusion.strip():
            missing.append("conclusion: falta definir el texto de la conclusión (usa set_conclusion).")

        op = draft.op.strip()
        if op not in self.VALID_OPS:
            missing.append(
                f"op: falta o es inválida '{op}' (usa set_transition con una de: next, call, return, emit, halt)."
            )
            return missing

        if op in {"next", "call"}:
            if not draft.next_ref.strip():
                missing.append(f"next_ref: obligatorio cuando op='{op}' (permitidas: {cell.allowed_next}).")
            elif cell.allowed_next and draft.next_ref.strip() not in cell.allowed_next:
                missing.append(
                    f"next_ref: '{draft.next_ref}' no está en allowed_next {cell.allowed_next}."
                )

        if op == "call" and draft.next_ref.strip() == "check_config":
            sym = str(draft.payload.get("target_symbol") or "").strip()
            fpath = str(draft.payload.get("target_file") or "").strip()
            if not sym:
                missing.append("payload.target_symbol: obligatorio al llamar a check_config (usa set_payload).")
            if not fpath:
                missing.append("payload.target_file: obligatorio al llamar a check_config (usa set_payload).")

        if op == "return" and not call_stack:
            missing.append("op='return' con call_stack vacío: usa op='emit' para cerrar.")

        return missing

    def _apply_builder_tool(
        self,
        tool_name: str,
        tool_args: dict[str, Any],
        cell: CellSpec,
        draft: TurnDraft,
        call_stack: list[str],
    ) -> tuple[dict[str, Any], bool]:
        """Ejecuta una herramienta del motor sobre el borrador. Retorna (resultado, listo_para_cerrar)."""
        if tool_name == "set_conclusion":
            text = str(tool_args.get("conclusion") or tool_args.get("text") or "").strip()
            if not text:
                return {"ok": False, "error": "conclusion vacía"}, False
            draft.conclusion = text
            return {"ok": True, "draft": draft.to_dict()}, False

        if tool_name == "set_payload":
            updates = tool_args.get("payload") if isinstance(tool_args.get("payload"), dict) else tool_args
            self._merge_dict(draft.payload, updates)
            return {"ok": True, "payload": draft.payload}, False

        if tool_name == "set_transition":
            op = str(tool_args.get("op") or "").strip()
            next_ref = str(tool_args.get("next_ref") or "").strip()
            if op not in self.VALID_OPS:
                return {"ok": False, "error": f"op inválida: '{op}'"}, False
            if op in {"next", "call"} and not next_ref and cell.allowed_next:
                next_ref = cell.allowed_next[0]
            if cell.allowed_next and op in {"next", "call"} and next_ref not in cell.allowed_next:
                return {
                    "ok": False,
                    "error": f"next_ref '{next_ref}' no permitido para '{cell.cell_id}' ({cell.allowed_next})",
                }, False
            draft.op = op
            draft.next_ref = next_ref if op in {"next", "call"} else ""
            return {"ok": True, "op": draft.op, "next_ref": draft.next_ref}, False

        if tool_name == "set_tool_args":
            args_dict = tool_args.get("tool_args") if isinstance(tool_args.get("tool_args"), dict) else tool_args
            self._merge_dict(draft.tool_args, args_dict)
            return {"ok": True, "tool_args": draft.tool_args}, False

        if tool_name == "inspect_draft":
            issues = self._validate_draft(cell, draft, call_stack)
            return {"ok": len(issues) == 0, "draft": draft.to_dict(), "missing": issues}, False

        if tool_name == "submit_conclusion":
            issues = self._validate_draft(cell, draft, call_stack)
            if issues:
                return {"ok": False, "error": "borrador incompleto", "missing": issues, "draft": draft.to_dict()}, False
            return {"ok": True, "submitted": draft.to_dict()}, True

        return {"ok": False, "error": f"herramienta_desconocida:{tool_name}"}, False

    def run(self, entry_cell: str, initial_state: ConclusionState) -> ConclusionState:
        current_id = entry_cell
        state = initial_state
        call_stack: list[str] = []
        called_with_signature: set[tuple[str, str, str]] = set()
        root_children = list(self.cells[entry_cell].allowed_next) if entry_cell in self.cells else []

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

            if self.config.auto_resolve_first_anchor and cell.cell_type == "technical":
                target_symbol = str(state.payload.get("target_symbol") or "").strip()
                target_file = str(state.payload.get("target_file") or "").strip()
                if not target_symbol and cell.anchors:
                    target_symbol = cell.anchors[0].symbol
                if not target_file and cell.anchors:
                    target_file = cell.anchors[0].file_path

                if target_symbol and target_file and not self._already_resolved_symbol(state, target_symbol):
                    trace_log(
                        f"    ancla -> resolviendo {target_symbol} en {target_file}",
                        self.config.live_trace,
                    )
                    tool_output = self.toolkit.extract_symbol(target_file, target_symbol)
                    snippet_preview = tool_output.get("snippet") or tool_output.get("error", "")
                    trace_log(f"    código -> {snippet_preview.replace(chr(10), ' / ')}", self.config.live_trace)
                    self._record_evidence(state, "resolve_symbol", tool_output)

            audited_symbols = self._extract_audited_symbols(state)
            # Una regla está pendiente mientras no haya retornado su veredicto a la raíz.
            # (Antes se miraba si el símbolo aparecía en la evidencia, que no garantiza un veredicto.)
            pending_rules = [c for c in root_children if c not in state.findings]

            draft = TurnDraft(
                conclusion="",
                payload=dict(state.payload),
                op="",
                next_ref="",
                tool_args={},
            )
            if current_id in self.RULE_SYMBOL_HINTS:
                draft.payload["target_symbol"] = self.RULE_SYMBOL_HINTS[current_id]
                draft.payload.setdefault("target_file", "config.py")

            system_prompt = self._build_system_prompt(cell, call_stack, state)
            builder_history: list[dict[str, Any]] = []
            submitted = False

            for b_iter in range(self.config.max_builder_iters):
                missing_now = self._validate_draft(cell, draft, call_stack)
                user_prompt = self._build_builder_prompt(
                    cell,
                    state,
                    draft,
                    missing_now,
                    audited_symbols,
                    pending_rules,
                    tool_output,
                    builder_history,
                )
                trace_log(
                    f"    llm -> construyendo respuesta en '{current_id}' (iter {b_iter + 1}/{self.config.max_builder_iters})...",
                    self.config.live_trace,
                )
                action_msg = self.llm.infer_json(system_prompt, user_prompt)
                action = str(action_msg.get("tool") or action_msg.get("action") or "").strip()
                args = action_msg.get("args") if isinstance(action_msg.get("args"), dict) else action_msg

                if action in {"resolve_symbol", "list_symbols", "search_symbol", "grep_text"} and cell.cell_type == "technical":
                    trace_log(f"    tool -> {action} {json.dumps(args, ensure_ascii=False)}", self.config.live_trace)
                    tool_output = self._run_repo_tool(action, args, cell)
                    preview = tool_output.get("snippet") or json.dumps(tool_output, ensure_ascii=False)
                    trace_log(f"    resultado -> {str(preview).replace(chr(10), ' / ')}", self.config.live_trace)
                    self._record_evidence(state, action, tool_output)
                    builder_history.append({"tool": action, "result": tool_output})
                    continue

                if not action:
                    if isinstance(action_msg.get("conclusion"), str) and action_msg["conclusion"].strip():
                        draft.conclusion = action_msg["conclusion"].strip()
                    if isinstance(action_msg.get("payload"), dict):
                        self._merge_dict(draft.payload, action_msg["payload"])
                    if isinstance(action_msg.get("op"), str) and action_msg["op"].strip():
                        draft.op = action_msg["op"].strip()
                    if isinstance(action_msg.get("next_ref"), str):
                        draft.next_ref = action_msg["next_ref"].strip()
                    issues = self._validate_draft(cell, draft, call_stack)
                    if not issues:
                        submitted = True
                        break
                    builder_history.append({"tool": "auto_check", "missing": issues, "draft": draft.to_dict()})
                    continue

                res, submitted = self._apply_builder_tool(action, args, cell, draft, call_stack)
                issues_after = self._validate_draft(cell, draft, call_stack)
                res["missing"] = issues_after
                trace_log(
                    f"    builder.{action} -> ok={res.get('ok')} {json.dumps(res, ensure_ascii=False)}",
                    self.config.live_trace,
                )
                builder_history.append({"tool": action, "result": res})
                if submitted:
                    break

                if action in {"set_conclusion", "set_transition", "set_payload"} and not issues_after:
                    trace_log("    builder -> borrador completo; confirmando cierre de turno.", self.config.live_trace)
                    submitted = True
                    break

            if not submitted:
                issues = self._validate_draft(cell, draft, call_stack)
                if not draft.conclusion.strip():
                    draft.conclusion = state.conclusion
                if not draft.op:
                    draft.op = "emit" if not call_stack else "return"
                trace_log(
                    f"    guarda -> borrador no confirmado tras {self.config.max_builder_iters} iters; pendientes={issues}.",
                    self.config.live_trace,
                )

            # La raíz no decide por sí sola cuándo terminar: mientras queden reglas sin
            # veredicto, el motor fuerza la llamada a la siguiente pendiente (orden fijo).
            if current_id == entry_cell and not call_stack and pending_rules:
                if draft.op != "call" or draft.next_ref not in pending_rules:
                    trace_log(
                        f"    guarda -> raíz con reglas pendientes {pending_rules}; "
                        f"'{draft.op or '-'}' -> call '{pending_rules[0]}'.",
                        self.config.live_trace,
                    )
                    draft.op = "call"
                    draft.next_ref = pending_rules[0]

            self._merge_dict(state.payload, draft.payload)
            state.conclusion = draft.conclusion.strip() or state.conclusion
            op = draft.op.strip()
            next_ref = draft.next_ref.strip()

            trace_log(f"    conclusión: {state.conclusion}", self.config.live_trace)

            if op in {"emit", "halt"}:
                if current_id == entry_cell and state.findings:
                    state.conclusion = self._compose_final_conclusion(state, root_children)
                trace_log(f"    fin ({op})", self.config.live_trace)
                self._print_state_snapshot("estado final", state, call_stack)
                return state

            if op == "call":
                if next_ref in self.RULE_SYMBOL_HINTS:
                    state.payload["target_symbol"] = self.RULE_SYMBOL_HINTS[next_ref]
                    state.payload.setdefault("target_file", "config.py")
                sig_symbol = str(state.payload.get("target_symbol") or "")
                call_sig = (current_id, next_ref, sig_symbol)
                if call_sig in called_with_signature and call_stack:
                    # Una subcélula que repite llamada ya tiene su respuesta: devolverla al
                    # llamador en vez de cortar toda la ejecución (perdía las reglas restantes).
                    trace_log(
                        f"    guarda -> llamada repetida '{current_id}' -> '{next_ref}'; convirtiendo en return.",
                        self.config.live_trace,
                    )
                    op = "return"

            if op == "call":
                if call_sig in called_with_signature:
                    trace_log(
                        f"    guarda -> llamada repetida '{current_id}' -> '{next_ref}' ({sig_symbol or 'sin símbolo'}); cerrando con emit.",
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
                called_with_signature.add(call_sig)
                call_stack.append(current_id)
                trace_log(f"    salto: call '{current_id}' -> '{next_ref}'", self.config.live_trace)
                self._print_state_snapshot("estado", state, call_stack)
                current_id = next_ref
                continue

            if op == "return":
                if call_stack:
                    caller = call_stack.pop()
                    if caller == entry_cell and not call_stack:
                        state.findings[current_id] = state.conclusion
                        trace_log(f"    veredicto registrado: {current_id}", self.config.live_trace)
                    trace_log(f"    salto: return '{current_id}' -> '{caller}'", self.config.live_trace)
                    self._print_state_snapshot("estado", state, call_stack)
                    current_id = caller
                    continue
                trace_log("    fin (return con stack vacío)", self.config.live_trace)
                self._print_state_snapshot("estado final", state, call_stack)
                return state

            # op == "next"
            if not next_ref and state.evidence:
                trace_log("    guarda -> next_ref vacío con evidencia; cerrando con emit.", self.config.live_trace)
                self._print_state_snapshot("estado final", state, call_stack)
                return state

            if not next_ref and cell.allowed_next:
                next_ref = cell.allowed_next[0]
                trace_log(
                    f"    guarda -> next_ref vacío; tomando primera salida permitida '{next_ref}'.",
                    self.config.live_trace,
                )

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

    @staticmethod
    def _compose_final_conclusion(state: ConclusionState, root_children: list[str]) -> str:
        """Une los veredictos de todas las reglas en orden fijo (no depende del LLM)."""
        ordered = [c for c in root_children if c in state.findings]
        ordered += [c for c in state.findings if c not in ordered]
        lines = [f"- {cell_id}: {state.findings[cell_id]}" for cell_id in ordered]
        return "Resultado de la auditoría:\n" + "\n".join(lines)

    def _run_repo_tool(self, op: str, args: dict[str, Any], cell: CellSpec) -> dict[str, Any]:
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
        repo_tools_doc = (
            "Herramientas de código (solo technical): "
            '{"tool": "resolve_symbol", "args": {"file_path": "...", "symbol": "..."}} | '
            '{"tool": "list_symbols", "args": {"file_path": "..."}} | '
            '{"tool": "search_symbol", "args": {"symbol": "..."}} | '
            '{"tool": "grep_text", "args": {"query": "...", "file_path": "..."}}.'
            if cell.cell_type == "technical"
            else "Esta célula es pura: no tiene herramientas de código."
        )
        return (
            "Eres un nodo de inferencia en una red de células basada en conclusiones (estilo silogismo).\n"
            "NO construyas el JSON final tú solo: el motor mantiene un borrador (draft) y te da herramientas "
            "para rellenarlo paso a paso hasta que no queden campos pendientes en missing_fields.\n"
            "En cada turno responde ÚNICAMENTE con un objeto JSON con esta forma:\n"
            '{"tool": "<nombre_herramienta>", "args": {...}}\n\n'
            "Herramientas del motor:\n"
            '- {"tool": "set_conclusion", "args": {"text": "..."}}\n'
            '- {"tool": "set_payload", "args": {"target_file": "...", "target_symbol": "..."}}\n'
            '- {"tool": "set_transition", "args": {"op": "next|call|return|emit|halt", "next_ref": "..."}}\n'
            '- {"tool": "inspect_draft", "args": {}}\n'
            '- {"tool": "submit_conclusion", "args": {}}\n'
            f"{repo_tools_doc}\n\n"
            f"ID de célula actual: {cell.cell_id}\n"
            f"Tipo de célula: {cell.cell_type}\n"
            f"Transiciones permitidas (para next/call): {cell.allowed_next}\n"
            f"Anclas declaradas: {json.dumps(anchors_info, ensure_ascii=False)}\n"
            f"Stack de retorno actual: {call_stack}\n"
            f"Evidencia ya obtenida en esta ejecución: {bool(state.evidence)}\n\n"
            f"CONTEXTO LOCAL DE LA CÉLULA:\n{cell.context_text}"
        )

    @staticmethod
    def _build_builder_prompt(
        cell: CellSpec,
        state: ConclusionState,
        draft: TurnDraft,
        missing_fields: list[str],
        audited_symbols: list[str],
        pending_rules: list[str],
        tool_output: dict[str, Any] | None,
        history: list[dict[str, Any]],
    ) -> str:
        data: dict[str, Any] = {
            "incoming_conclusion": state.conclusion,
            "scope_guard": state.scope_guard,
            "state_payload": state.payload,
            "audited_symbols": audited_symbols,
            "pending_rule_cells": pending_rules,
            "rule_findings": state.findings,
            "recent_evidence": state.evidence,
            "current_draft": draft.to_dict(),
            "missing_fields": missing_fields,
            "builder_steps": history[-4:],
        }
        if tool_output is not None:
            data["tool_result"] = tool_output
        return json.dumps(data, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    base_dir = Path(__file__).parent
    cells_dir = base_dir / "cells"

    config = EngineConfig(
        model="qwen2.5:7b",
        live_trace=True,
        verbose_json_trace=False,
        request_timeout_sec=120,
    )
    toolkit = RepoToolkit(project_root=base_dir, max_snippet_chars=config.max_snippet_chars)
    llm = OllamaClient(config)
    cells = load_json_cells(cells_dir)
    engine = ConclusionCellEngine(cells, toolkit, llm, config)

    result = engine.run(
        entry_cell="router_reglas",
        initial_state=ConclusionState(
            conclusion="Auditar parámetros críticos de config.py.",
            scope_guard="No modificar archivos del proyecto.",
            payload={"target_file": "config.py", "target_symbol": "MAX_RETRIES"},
        ),
    )
    print("\n=== CONCLUSIÓN FINAL ===", flush=True)
    print(result.conclusion, flush=True)
