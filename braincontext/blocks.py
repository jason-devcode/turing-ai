"""Bloques anclados: leer, localizar y editar ficheros por bloques, sin depender de números de línea (ADR 0007).

Funciones puras sobre texto. Las herramientas que leen/escriben disco están en codetools.py.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import re
import textwrap
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Block:
    path: str
    kind: str
    signature: str
    start: int  # 1-based, inclusive (solo informativo)
    end: int
    content: str
    indent: int = 0
    parent: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def hash(self) -> str:
        return content_hash(self.content)

    def ref(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": self.kind,
            "signature": self.signature,
            "hash": self.hash,
            "lines": f"{self.start}-{self.end}",
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.ref(), "content": self.content}


class BlockError(Exception):
    """No se pudo realizar la operación sobre bloques."""


def content_hash(text: str) -> str:
    normalized = "\n".join(line.rstrip() for line in text.strip("\n").splitlines())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]


def file_kind(file_path: str) -> str:
    lower = file_path.lower()
    if lower.endswith(".py"):
        return "python"
    if lower.endswith((".md", ".markdown")):
        return "markdown"
    return "text"


def _lines(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    return lines


def _uniquify(blocks: list[Block]) -> list[Block]:
    seen: dict[str, int] = {}
    for b in blocks:
        n = seen.get(b.path, 0) + 1
        seen[b.path] = n
        if n > 1:
            b.path = f"{b.path}#{n}"
    return blocks


# --- Python -----------------------------------------------------------------


def _func_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    sig = f"{prefix} {node.name}({ast.unparse(node.args)})"
    if node.returns is not None:
        sig += f" -> {ast.unparse(node.returns)}"
    return sig


def _class_signature(node: ast.ClassDef) -> str:
    bases = [ast.unparse(b) for b in node.bases] + [ast.unparse(k) for k in node.keywords]
    return f"class {node.name}({', '.join(bases)})" if bases else f"class {node.name}"


def _node_start(node: ast.stmt) -> int:
    decos = getattr(node, "decorator_list", None) or []
    return min([d.lineno for d in decos] + [node.lineno])


def _python_blocks(text: str) -> list[Block]:
    tree = ast.parse(text)
    lines = _lines(text)

    def seg(start: int, end: int) -> str:
        return "".join(lines[start - 1 : end])

    blocks: list[Block] = []
    counters: dict[str, int] = {}

    def counted(kind: str) -> str:
        counters[kind] = counters.get(kind, 0) + 1
        return f"{kind}#{counters[kind]}"

    for i, node in enumerate(tree.body):
        start, end = _node_start(node), node.end_lineno or node.lineno
        if i == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            blocks.append(Block("__doc__", "docstring", '"""docstring"""', start, end, seg(start, end)))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            prev = blocks[-1] if blocks else None
            gap = seg(prev.end + 1, start - 1) if prev else "x"
            if prev is not None and prev.kind == "imports" and not gap.strip():
                prev.end = end
                prev.content = seg(prev.start, end)
            else:
                path = "imports" if not any(b.kind == "imports" for b in blocks) else counted("imports")
                blocks.append(Block(path, "imports", "imports", start, end, seg(start, end)))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            blocks.append(Block(node.name, "function", _func_signature(node), start, end, seg(start, end), node.col_offset))
        elif isinstance(node, ast.ClassDef):
            only_pass = len(node.body) == 1 and isinstance(node.body[0], ast.Pass)
            extra = {"pass_line": node.body[0].lineno} if only_pass else {}
            blocks.append(Block(node.name, "class", _class_signature(node), start, end, seg(start, end), node.col_offset, extra=extra))
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    cs, ce = _node_start(child), child.end_lineno or child.lineno
                    blocks.append(Block(f"{node.name}.{child.name}", "method", _func_signature(child), cs, ce, seg(cs, ce), child.col_offset, parent=node.name))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [t.id for t in targets if isinstance(t, ast.Name)]
            path = names[0] if names else counted("assign")
            blocks.append(Block(path, "assign", seg(start, start).strip()[:120], start, end, seg(start, end)))
        elif isinstance(node, ast.If) and "__name__" in ast.unparse(node.test) and "__main__" in ast.unparse(node.test):
            blocks.append(Block("__main__", "main", f"if {ast.unparse(node.test)}", start, end, seg(start, end)))
        else:
            blocks.append(Block(counted("stmt"), "stmt", seg(start, start).strip()[:120], start, end, seg(start, end)))
    return _uniquify(blocks)


# --- Markdown y texto ---------------------------------------------------------

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


def _markdown_blocks(text: str) -> list[Block]:
    lines = _lines(text)
    headings: list[tuple[int, int, str]] = []  # (line, level, title)
    fences: list[tuple[int, int]] = []
    in_fence: int | None = None
    for n, line in enumerate(lines, start=1):
        if _FENCE.match(line):
            if in_fence is None:
                in_fence = n
            else:
                fences.append((in_fence, n))
                in_fence = None
            continue
        if in_fence is None:
            m = _HEADING.match(line.rstrip("\n"))
            if m:
                headings.append((n, len(m.group(1)), m.group(2).strip()))

    blocks: list[Block] = []
    total = len(lines)
    first = headings[0][0] if headings else total + 1
    if "".join(lines[: first - 1]).strip():
        blocks.append(Block("__preambulo__", "text", lines[0].strip()[:80], 1, first - 1, "".join(lines[: first - 1])))

    stack: list[tuple[int, str]] = []
    for idx, (n, level, title) in enumerate(headings):
        end = total
        for n2, level2, _ in headings[idx + 1 :]:
            if level2 <= level:
                end = n2 - 1
                break
        while stack and stack[-1][0] >= level:
            stack.pop()
        parent = "/".join(t for _, t in stack) or None
        stack.append((level, title))
        path = "/".join(t for _, t in stack)
        blocks.append(Block(path, "section", lines[n - 1].strip(), n, end, "".join(lines[n - 1 : end]), parent=parent, extra={"level": level}))

    code_counts: dict[str, int] = {}
    for fs, fe in fences:
        owner = None
        for b in blocks:
            if b.kind == "section" and b.start <= fs <= b.end and (owner is None or b.start >= owner.start):
                owner = b
        base = owner.path if owner else "__preambulo__"
        code_counts[base] = code_counts.get(base, 0) + 1
        blocks.append(Block(f"{base}/code#{code_counts[base]}", "code", lines[fs - 1].strip(), fs, fe, "".join(lines[fs - 1 : fe]), parent=owner.path if owner else None))
    blocks.sort(key=lambda b: (b.start, -b.end))
    return _uniquify(blocks)


def _text_blocks(text: str) -> list[Block]:
    lines = _lines(text)
    blocks: list[Block] = []
    start: int | None = None
    for n, line in enumerate(lines + ["\n"], start=1):
        if line.strip() and start is None:
            start = n
        elif not line.strip() and start is not None:
            content = "".join(lines[start - 1 : n - 1])
            blocks.append(Block(f"p#{len(blocks) + 1}", "paragraph", lines[start - 1].strip()[:80], start, n - 1, content))
            start = None
    return blocks


def parse_blocks(text: str, file_path: str) -> list[Block]:
    """Divide un fichero en bloques. Python inválido se trata como texto (con aviso en extra)."""
    kind = file_kind(file_path)
    if kind == "python":
        try:
            return _python_blocks(text)
        except SyntaxError as exc:
            blocks = _text_blocks(text)
            for b in blocks:
                b.extra["syntax_error"] = f"línea {exc.lineno}: {exc.msg}"
            return blocks
    if kind == "markdown":
        return _markdown_blocks(text)
    return _text_blocks(text)


def outline(blocks: list[Block]) -> list[dict[str, Any]]:
    return [b.ref() for b in blocks]


# --- Localización -------------------------------------------------------------


def _last_segment(path: str) -> str:
    return re.split(r"[./]", path)[-1]


def _norm_sig(sig: str) -> str:
    return re.sub(r"\s+", "", sig)


def find_block(blocks: list[Block], ref: str | dict[str, Any]) -> tuple[Block | None, str]:
    """Localiza un bloque. Devuelve (bloque, método) con método en path|hash|signature|name|fuzzy|not_found."""
    if isinstance(ref, str):
        ref = {"path": ref}
    path = ref.get("path") or ""
    h = ref.get("hash")
    sig = ref.get("signature")

    for b in blocks:
        if b.path == path:
            return b, "path"
    if h:
        matches = [b for b in blocks if b.hash == h]
        if len(matches) == 1:
            return matches[0], "hash"
    if sig:
        matches = [b for b in blocks if _norm_sig(b.signature) == _norm_sig(sig)]
        if len(matches) == 1:
            return matches[0], "signature"
    if path:
        seg = _last_segment(path)
        matches = [b for b in blocks if _last_segment(b.path) == seg]
        if len(matches) == 1:
            return matches[0], "name"
        close = difflib.get_close_matches(path, [b.path for b in blocks], n=1, cutoff=0.8)
        if close:
            return next(b for b in blocks if b.path == close[0]), "fuzzy"
    return None, "not_found"


def locate_line(blocks: list[Block], line: int) -> Block | None:
    """Bloque más interno que contiene una línea (para mapear trazas a bloques)."""
    containing = [b for b in blocks if b.start <= line <= b.end]
    return min(containing, key=lambda b: b.end - b.start) if containing else None


def blocks_containing(blocks: list[Block], text: str, kinds: set[str] | None = None) -> list[Block]:
    pattern = re.compile(rf"\b{re.escape(text)}\b")
    return [b for b in blocks if (kinds is None or b.kind in kinds) and pattern.search(b.content)]


# --- Edición -------------------------------------------------------------------


def strip_code_fences(content: str) -> str:
    """Quita un bloque ```python ... ``` que envuelva todo el contenido (frecuente en LLMs)."""
    m = re.match(r"^\s*```[\w+-]*\n(.*?)\n?```\s*$", content, re.S)
    return m.group(1) if m else content


def reindent(content: str, indent: int) -> str:
    body = textwrap.dedent(strip_code_fences(content).replace("\t", "    ")).strip("\n")
    pad = " " * indent
    return "\n".join((pad + line) if line.strip() else "" for line in body.splitlines()) + "\n"


def replace_in_text(text: str, block: Block, new_content: str) -> str:
    lines = _lines(text)
    return "".join(lines[: block.start - 1]) + reindent(new_content, block.indent) + "".join(lines[block.end :])


def delete_in_text(text: str, block: Block) -> str:
    lines = _lines(text)
    return "".join(lines[: block.start - 1]) + "".join(lines[block.end :])


def insert_in_text(
    text: str,
    blocks: list[Block],
    content: str,
    kind: str,
    parent: str | dict[str, Any] | None = None,
    after: str | dict[str, Any] | None = None,
) -> str:
    lines = _lines(text)
    gap_top = "\n\n" if kind == "python" else "\n"
    if parent is not None:
        pb, _ = find_block(blocks, parent)
        if pb is None:
            raise BlockError(f"bloque padre no encontrado: {parent}")
        if kind == "python":
            if pb.kind != "class":
                raise BlockError(f"solo se puede insertar dentro de una clase; '{pb.path}' es {pb.kind}")
            new = reindent(content, pb.indent + 4)
            pass_line = pb.extra.get("pass_line")
            if pass_line:
                return "".join(lines[: pass_line - 1]) + new + "".join(lines[pass_line:])
            return "".join(lines[: pb.end]) + "\n" + new + "".join(lines[pb.end :])
        new = reindent(content, 0)
        return "".join(lines[: pb.end]).rstrip("\n") + "\n\n" + new + "".join(lines[pb.end :])
    if after is not None:
        ab, _ = find_block(blocks, after)
        if ab is None:
            raise BlockError(f"bloque de referencia no encontrado: {after}")
        sep = "\n" if (kind != "python" or ab.indent) else "\n\n"
        return "".join(lines[: ab.end]) + sep + reindent(content, ab.indent) + "".join(lines[ab.end :])
    head = "".join(lines).rstrip("\n")
    return (head + gap_top if head else "") + reindent(content, 0)


def ensure_imports_in_text(text: str, blocks: list[Block], imports: list[str]) -> tuple[str, list[str]]:
    """Añade las líneas de import que falten. Devuelve (texto, añadidos)."""
    present = {line.strip() for b in blocks if b.kind == "imports" for line in b.content.splitlines()}
    to_add: list[str] = []
    for imp in imports:
        line = imp.strip()
        if not line or line in present or line in to_add:
            continue
        try:
            node = ast.parse(line).body
        except SyntaxError as exc:
            raise BlockError(f"import inválido '{line}': {exc.msg}") from exc
        if len(node) != 1 or not isinstance(node[0], (ast.Import, ast.ImportFrom)):
            raise BlockError(f"no es una sentencia import: '{line}'")
        to_add.append(line)
    if not to_add:
        return text, []
    lines = _lines(text)
    addition = "\n".join(to_add) + "\n"
    imports_blocks = [b for b in blocks if b.kind == "imports"]
    if imports_blocks:
        at = imports_blocks[-1].end
        return "".join(lines[:at]) + addition + "".join(lines[at:]), to_add
    doc = next((b for b in blocks if b.kind == "docstring"), None)
    if doc:
        return "".join(lines[: doc.end]) + "\n" + addition + "".join(lines[doc.end :]), to_add
    rest = "".join(lines)
    return addition + ("\n\n" + rest.lstrip("\n") if rest.strip() else ""), to_add


def python_syntax_error(text: str) -> str | None:
    try:
        ast.parse(text)
    except SyntaxError as exc:  # con el texto de la línea, como un compilador
        texto = (exc.text or "").strip()
        return f"línea {exc.lineno}: {exc.msg}" + (f": `{texto[:120]}`" if texto else "")
    return None
