"""Herramientas de ficheros por bloques y de ejecución de tests (ADR 0007, 0008).

Las herramientas de edición devuelven resultados estructurados ({"ok": false, "error": ...})
en lugar de lanzar excepciones, para que la red pueda decidir (reintentar, revertir, informar).
ToolError se reserva para errores de uso (p. ej. rutas fuera del proyecto).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import ast
import textwrap

from .blocks import (
    strip_code_fences,
    BlockError,
    Block,
    blocks_containing,
    content_hash,
    ensure_imports_in_text,
    file_kind,
    find_block,
    insert_in_text,
    locate_line,
    outline as blocks_outline,
    parse_blocks,
    python_syntax_error,
    replace_in_text,
)
from .tools import ToolContext, ToolError, ToolRegistry


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".bc-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _load(ctx: ToolContext, file_path: str) -> tuple[Path, str, list[Block]]:
    path = ctx.safe_path(file_path)
    if not path.is_file():
        raise FileNotFoundError(file_path)
    text = path.read_text(encoding="utf-8", errors="replace")
    return path, text, parse_blocks(text, file_path)


def _fail(error: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "error": error, **extra}


# --- Validación estándar (ADR 0029): ruff + comprobación de importación -------------------

_RUFF_SELECT = "E9,F"
_RUFF_IGNORE = "F841,F541"  # variables locales sin usar y f-strings sin variables: estilo, no errores


def ruff_path() -> str:
    """Ruff es obligatorio para editar código (ADR 0029). Se busca junto al intérprete (entorno virtual) o en el PATH."""
    candidato = Path(sys.executable).parent / "ruff"
    if candidato.is_file():
        return str(candidato)
    encontrado = shutil.which("ruff")
    if encontrado:
        return encontrado
    raise ToolError("ruff no está instalado: activa el entorno virtual (env/) e instala las dependencias con "
                    "'pip install -r requirements.txt'")


def _ruff(args: list[str], texto: str, file_path: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [ruff_path(), *args, "--isolated", "--stdin-filename", file_path, "-"],
        input=texto, capture_output=True, text=True, timeout=30,
    )


def validar_python(texto: str, file_path: str) -> tuple[str, list[dict[str, Any]]]:
    """Corrige imports no usados (salvo en tests) y devuelve (texto, errores E9/F de ruff con línea, código y mensaje)."""
    es_test = Path(file_path).parts[:1] == ("tests",) or Path(file_path).name.startswith("test_")
    if not es_test:
        fix = _ruff(["check", "--fix", "--select", "F401", "--exit-zero", "--quiet"], texto, file_path)
        if fix.returncode == 0 and fix.stdout.strip():
            texto = fix.stdout
    ignore = _RUFF_IGNORE + (",F401" if es_test else "")
    res = _ruff(["check", "--select", _RUFF_SELECT, "--ignore", ignore, "--output-format", "json", "--exit-zero"], texto, file_path)
    try:
        crudos = json.loads(res.stdout or "[]")
    except json.JSONDecodeError:
        raise ToolError(f"ruff no devolvió JSON: {(res.stderr or res.stdout)[-300:]}")
    errores = [{"linea": e["location"]["row"], "codigo": e["code"] or "E999", "mensaje": e["message"]} for e in crudos]
    return texto, errores


def comprobar_importacion(root: Path, file_path: str, timeout: int = 20) -> str | None:
    """Importa el módulo editado en un subproceso aislado. Devuelve el error de Python o None."""
    partes = list(Path(file_path).with_suffix("").parts)
    if partes and partes[-1] == "__init__":
        partes = partes[:-1]
    if not partes:
        return None
    modulo = ".".join(partes)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", str(root)),
           "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0"}
    try:
        proc = subprocess.run([sys.executable, "-c", f"import importlib; importlib.import_module({modulo!r})"],
                              cwd=root, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return f"importar {modulo} tardó más de {timeout} s"
    if proc.returncode == 0:
        return None
    lineas = [l for l in proc.stderr.strip().splitlines() if l.strip()]
    return lineas[-1] if lineas else f"no se pudo importar {modulo}"


def _rango_bloques(texto: str, file_path: str, rutas: list[str] | None) -> list[tuple[int, int]]:
    if not rutas:
        return []
    bloques = parse_blocks(texto, file_path)
    rangos = []
    for ruta in rutas:
        b, _ = find_block(bloques, ruta)
        if b is not None:
            rangos.append((b.start, b.end))
    return rangos


def _commit(target: Path, file_path: str, new_text: str, bloques: list[str] | None = None, root: Path | None = None, **extra: Any) -> dict[str, Any]:
    """Escribe tras validar. En Python: sintaxis, ruff (errores en los bloques editados) e importación del módulo (ADR 0029)."""
    if file_kind(file_path) == "python":
        err = python_syntax_error(new_text)
        if err:
            return _fail(f"el resultado no compila ({err}); no se ha escrito", **extra)
        if bloques is not None:
            new_text, errores = validar_python(new_text, file_path)
            rangos = _rango_bloques(new_text, file_path, bloques)
            propios = [e for e in errores if e["codigo"].startswith("E9") or any(a <= e["linea"] <= b for a, b in rangos)]
            if propios:
                detalle = "; ".join(f"{e['codigo']} línea {e['linea']}: {e['mensaje']}" for e in propios[:5])
                return _fail(f"ruff: {detalle}", ruff=propios, **extra)
    anterior = target.read_text(encoding="utf-8") if target.is_file() else None
    _write_atomic(target, new_text)
    if file_kind(file_path) == "python" and bloques is not None and root is not None:
        fallo = comprobar_importacion(root, file_path)
        if fallo:
            if anterior is None:
                target.unlink()
            else:
                _write_atomic(target, anterior)
            return _fail(f"el módulo no se puede importar tras el cambio ({fallo}); no se ha aplicado", **extra)
    return {"ok": True, "error": None, **extra}


# --- Lectura --------------------------------------------------------------------


def read_file(ctx: ToolContext, file_path: str) -> str:
    """Contenido completo de un fichero del proyecto (usar con moderación: mejor por bloques)."""
    return ctx.read_text(file_path)


def outline(ctx: ToolContext, file_path: str) -> list[dict[str, Any]]:
    """Índice de bloques de un fichero: ruta, tipo, firma, hash y líneas (sin contenido)."""
    try:
        _, _, blocks = _load(ctx, file_path)
    except FileNotFoundError as exc:
        raise ToolError(f"fichero no encontrado: {exc}") from exc
    return blocks_outline(blocks)


def read_block(ctx: ToolContext, file_path: str, block: Any) -> dict[str, Any]:
    """Un bloque por ruta o referencia {path, hash, signature}; informa de cómo se encontró."""
    try:
        _, _, blocks = _load(ctx, file_path)
    except FileNotFoundError:
        return {"found": False, "error": f"fichero no encontrado: {file_path}"}
    found, how = find_block(blocks, block)
    if found is None:
        return {"found": False, "error": f"bloque no encontrado: {block}", "disponibles": [b.path for b in blocks]}
    return {"found": True, "matched_by": how, "file": file_path, **found.to_dict()}


def find_blocks(ctx: ToolContext, file_path: str, contains: str, kinds: list[str] | None = None) -> list[dict[str, Any]]:
    """Bloques cuyo contenido menciona un identificador (p. ej. los tests de una función)."""
    try:
        _, _, blocks = _load(ctx, file_path)
    except FileNotFoundError:
        return []
    return [b.to_dict() for b in blocks_containing(blocks, contains, set(kinds) if kinds else None)]


def check_python(ctx: ToolContext, file_path: str) -> dict[str, Any]:
    """Comprueba que un fichero Python compila."""
    try:
        text = ctx.read_text(file_path)
    except ToolError as exc:
        return _fail(str(exc))
    err = python_syntax_error(text)
    return {"ok": err is None, "error": err}


# --- Escritura (efecto "write") ---------------------------------------------------


def make_dirs(ctx: ToolContext, path: str) -> dict[str, Any]:
    """Crea un directorio (y sus padres) dentro del proyecto."""
    target = ctx.safe_path(path)
    target.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "path": path}


def write_file(ctx: ToolContext, file_path: str, content: str, overwrite: bool = False) -> dict[str, Any]:
    """Crea un fichero. No sobrescribe salvo overwrite=true. Python debe compilar."""
    path = ctx.safe_path(file_path)
    if path.exists() and not overwrite:
        return _fail(f"ya existe: {file_path}", path=file_path)
    return _commit(path, file_path, content if content.endswith("\n") else content + "\n", path=file_path, hash=content_hash(content))


def _definicion(content: str) -> str | None:
    """Nombre de la primera función o clase definida en el contenido (para localizar el bloque tras editarlo)."""
    try:
        cuerpo = ast.parse(textwrap.dedent(strip_code_fences(content))).body
    except SyntaxError:
        return None
    return next((n.name for n in cuerpo if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))), None)


def replace_block(ctx: ToolContext, file_path: str, block: Any, content: str, expected_hash: str | None = None) -> dict[str, Any]:
    """Sustituye un bloque. Si expected_hash no coincide con el bloque actual, no escribe (conflicto)."""
    try:
        path, text, blocks = _load(ctx, file_path)
    except FileNotFoundError:
        return _fail(f"fichero no encontrado: {file_path}")
    if not isinstance(content, str) or not content.strip():
        return _fail("contenido vacío")
    found, how = find_block(blocks, block)
    if found is None:
        return _fail(f"bloque no encontrado: {block}", disponibles=[b.path for b in blocks])
    base = {"path": found.path, "matched_by": how, "old_hash": found.hash, "previous_content": found.content}
    if expected_hash and found.hash != expected_hash:
        return _fail(f"conflicto: el bloque cambió desde que se leyó (esperado {expected_hash}, actual {found.hash})", **base)
    new_text = replace_in_text(text, found, content)
    nuevo_nombre = _definicion(content) or found.path
    ruta_nueva = f"{found.parent}.{nuevo_nombre}" if found.parent else nuevo_nombre
    result = _commit(path, file_path, new_text, bloques=[ruta_nueva, found.path], root=ctx.project_root, **base)
    if result["ok"]:
        new_found, _ = find_block(parse_blocks(new_text, file_path), found.path)
        result["new_hash"] = new_found.hash if new_found else None
        result["new_path"] = new_found.path if new_found else None
    return result


def insert_block(ctx: ToolContext, file_path: str, content: str, parent: Any = None, after: Any = None) -> dict[str, Any]:
    """Inserta un bloque dentro de una clase/sección (parent), después de otro bloque (after) o al final."""
    try:
        path, text, blocks = _load(ctx, file_path)
    except FileNotFoundError:
        return _fail(f"fichero no encontrado: {file_path}")
    if not isinstance(content, str) or not content.strip():
        return _fail("contenido vacío")
    try:
        new_text = insert_in_text(text, blocks, content, file_kind(file_path), parent=parent, after=after)
    except BlockError as exc:
        return _fail(str(exc))
    before = {b.path for b in blocks}
    nuevos = [b.path for b in parse_blocks(new_text, file_path) if b.path not in before] if file_kind(file_path) != "python" or python_syntax_error(new_text) is None else []
    result = _commit(path, file_path, new_text, bloques=nuevos, root=ctx.project_root)
    if result["ok"]:
        result["nuevos_bloques"] = [b.path for b in parse_blocks(new_text, file_path) if b.path not in before]
    return result


def ensure_imports(ctx: ToolContext, file_path: str, imports: list[str]) -> dict[str, Any]:
    """Añade las líneas de import que falten."""
    try:
        path, text, blocks = _load(ctx, file_path)
    except FileNotFoundError:
        return _fail(f"fichero no encontrado: {file_path}")
    try:
        new_text, added = ensure_imports_in_text(text, blocks, list(imports or []))
    except BlockError as exc:
        return _fail(str(exc))
    if not added:
        return {"ok": True, "error": None, "added": []}
    return _commit(path, file_path, new_text, added=added)


# --- Ejecución de tests (efecto "exec") -----------------------------------------------

_RUNNER = r"""
import json, os, re, shutil, sys, tempfile, traceback, unittest
root = os.getcwd()
def add(out, filename, line, function):
    fn = os.path.abspath(filename)
    if fn.startswith(root + os.sep):
        out.append({"file": os.path.relpath(fn, root), "line": int(line or 1), "function": function})
def frames(tb, value):
    out = []
    for fs in traceback.extract_tb(tb):
        add(out, fs.filename, fs.lineno, fs.name)
    # Errores de importación: unittest los envuelve en un ImportError con el traceback como texto.
    for m in re.finditer(r'File "([^"]+)", line (\d+)(?:, in (\S+))?', str(value)):
        add(out, m.group(1), m.group(2), m.group(3) or "<module>")
    if isinstance(value, SyntaxError) and value.filename:
        add(out, value.filename, value.lineno, "<module>")
    return out
class R(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.items, self.ids = [], []
    def startTest(self, test):
        super().startTest(test)
        self.ids.append(test.id())
    def _add(self, test, err, kind):
        etype, value, tb = err
        msg = "".join(traceback.format_exception_only(etype, value)).strip()
        self.items.append({"test": test.id(), "tipo": kind, "mensaje": msg[:1500], "traza": frames(tb, value)})
    def addFailure(self, test, err):
        super().addFailure(test, err); self._add(test, err, "fail")
    def addError(self, test, err):
        super().addError(test, err); self._add(test, err, "error")
suite = unittest.defaultTestLoader.discover(os.path.join(root, sys.argv[1]), pattern=sys.argv[2], top_level_dir=root)
r = R()
# Aislamiento: los tests se ejecutan en un directorio de trabajo temporal, así una ruta relativa
# ('tienda.json') nunca toca los ficheros del proyecto (sus datos reales).
aislado = tempfile.mkdtemp(prefix="bc_tests_")
os.chdir(aislado)
try:
    suite.run(r)
finally:
    os.chdir(root)
    shutil.rmtree(aislado, ignore_errors=True)
sys.stdout.write("\n@@BRAINCONTEXT@@" + json.dumps({"total": r.testsRun, "tests": r.ids, "fallos": r.items}) + "\n")
"""


def _test_location(test_id: str, start_dir: str) -> tuple[str | None, str | None]:
    """'tests.test_mod.TestMod.test_x' -> ('tests/test_mod.py', 'TestMod.test_x')."""
    parts = test_id.split(".")
    for i in range(len(parts), 0, -1):
        candidate = "/".join(parts[:i]) + ".py"
        if candidate.startswith(start_dir.rstrip("/") + "/"):
            return candidate, ".".join(parts[i:]) or None
    return None, None


def _annotate(ctx: ToolContext, fallo: dict[str, Any], start_dir: str) -> dict[str, Any]:
    traza = fallo.get("traza", [])
    prefix = start_dir.rstrip("/") + "/"
    impl = next((f for f in reversed(traza) if not f["file"].startswith(prefix)), None)
    test = next((f for f in reversed(traza) if f["file"].startswith(prefix)), None)

    def block_at(frame: dict[str, Any] | None) -> tuple[str | None, str | None]:
        if frame is None:
            return None, None
        try:
            _, _, blocks = _load(ctx, frame["file"])
        except (FileNotFoundError, ToolError):
            return frame["file"], None
        b = locate_line(blocks, frame["line"])
        return frame["file"], b.path if b else None

    fallo["impl_archivo"], fallo["impl_bloque"] = block_at(impl)
    fallo["test_archivo"], fallo["test_bloque"] = block_at(test)
    if fallo["test_archivo"] is None:
        fallo["test_archivo"], fallo["test_bloque"] = _test_location(fallo["test"], start_dir)
    return fallo


def run_tests(ctx: ToolContext, start_dir: str = "tests", pattern: str = "test*.py", timeout: int = 60) -> dict[str, Any]:
    """Ejecuta los tests unittest del proyecto en un subproceso y devuelve los fallos estructurados."""
    root = ctx.project_root.resolve()
    ctx.safe_path(start_dir)
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", str(root)),
        "PYTHONPATH": str(root),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
    }
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _RUNNER, start_dir, pattern],
            cwd=root, env=env, capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"timeout ({timeout} s)", "total": 0, "tests": [], "fallos": [], "pasan": 0, "firma": "timeout"}
    marker = "@@BRAINCONTEXT@@"
    line = next((l for l in reversed(proc.stdout.splitlines()) if l.startswith(marker)), None)
    if line is None:
        tail = (proc.stderr or proc.stdout)[-1500:]
        return {"ok": False, "error": f"el runner no devolvió resultado: {tail}", "total": 0, "tests": [], "fallos": [], "pasan": 0, "firma": "runner:" + tail[-200:]}
    data = json.loads(line[len(marker):])
    fallos = [_annotate(ctx, f, start_dir) for f in data["fallos"]]
    firma = "|".join(sorted(f"{f['test']}:{f['tipo']}:{f['mensaje'].splitlines()[-1][:200] if f['mensaje'] else ''}" for f in fallos))
    total = data["total"]
    return {
        "ok": total > 0 and not fallos,
        "error": None if total > 0 else "no se encontraron tests",
        "total": total,
        "pasan": total - len({f["test"] for f in fallos}),
        "tests": data["tests"],
        "fallos": fallos,
        "firma": firma,
    }


def compare_runs(ctx: ToolContext, before: Any, after: Any) -> dict[str, Any]:
    """Compara dos ejecuciones de run_tests: arreglados, rotos (regresión) y que siguen fallando."""
    if not isinstance(after, dict):
        raise ToolError("compare_runs requiere 'after' (resultado de run_tests)")
    failing_after = {f["test"] for f in after.get("fallos", [])}
    if not isinstance(before, dict):
        return {"fixed": [], "broken": [], "still_failing": sorted(failing_after), "regression": False}
    failing_before = {f["test"] for f in before.get("fallos", [])}
    passing_before = set(before.get("tests", [])) - failing_before
    passing_after = set(after.get("tests", [])) - failing_after
    # Un test que pasaba y ahora falla o ha desaparecido (p. ej. su fichero ya no se importa) está roto.
    broken = sorted(passing_before - passing_after)
    return {
        "fixed": sorted(failing_before - failing_after),
        "broken": broken,
        "still_failing": sorted(failing_after & failing_before),
        "regression": bool(broken),
    }


def register_code_tools(registry: ToolRegistry) -> None:
    registry.register("read_file", read_file)
    registry.register("outline", outline)
    registry.register("read_block", read_block)
    registry.register("find_blocks", find_blocks)
    registry.register("check_python", check_python)
    registry.register("compare_runs", compare_runs)
    registry.register("make_dirs", make_dirs, effect="write")
    registry.register("write_file", write_file, effect="write")
    registry.register("replace_block", replace_block, effect="write")
    registry.register("insert_block", insert_block, effect="write")
    registry.register("ensure_imports", ensure_imports, effect="write")
    registry.register("run_tests", run_tests, effect="exec")
