import json
import tempfile
from pathlib import Path
from typing import Any


def make_domain(cells: list[dict[str, Any]], entry: str, facts: dict[str, Any] | None = None,
                files: dict[str, str] | None = None, tools_py: str | None = None) -> Path:
    """Crea un dominio temporal en disco y devuelve su directorio."""
    root = Path(tempfile.mkdtemp(prefix="braincontext_test_"))
    (root / "cells").mkdir()
    (root / "project").mkdir()
    (root / "domain.json").write_text(
        json.dumps({"name": "test", "entry": entry, "project_root": "project", "facts": facts or {}}),
        encoding="utf-8",
    )
    for cell in cells:
        (root / "cells" / f"{cell['id']}.json").write_text(json.dumps(cell), encoding="utf-8")
    for rel, content in (files or {}).items():
        path = root / "project" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    if tools_py is not None:
        (root / "tools.py").write_text(tools_py, encoding="utf-8")
    return root


def json_a_texto(raw: str) -> str:
    """ADR 0031: convierte una respuesta simulada en JSON al formato de texto de las células de código
    (líneas 'campo: valor' y un bloque ```python con el código)."""
    valor = json.loads(raw)
    lineas = [f"{k}: {v}" for k, v in valor.items() if k not in {"codigo", "imports"}]
    imports = "".join(f"{linea}\n" for linea in valor.get("imports") or [])
    return "\n".join(lineas + [f"```python\n{imports}{valor.get('codigo', '')}```"])


def ficha_a_json(user: str) -> str:
    """Inversa de braincontext.llm.ficha_de_datos para los LLM simulados: devuelve el mensaje con la forma
    JSON {"datos": {...}} (y el sufijo de errores, si lo hay)."""
    cuerpo, sep, resto = user.partition("\n\nTu respuesta anterior")
    datos: dict[str, Any] = {}
    clave = None
    bloque: list[str] = []

    def cerrar() -> None:
        if clave is not None and bloque:
            texto = "\n".join(l[4:] for l in bloque)
            try:
                datos[clave] = json.loads(texto)
            except json.JSONDecodeError:
                datos[clave] = texto

    for linea in cuerpo.splitlines()[1:]:
        if linea.startswith("- "):
            cerrar()
            clave, _, valor = linea[2:].partition(":")
            bloque = []
            valor = valor.strip()
            if valor:
                try:
                    datos[clave] = json.loads(valor)
                except json.JSONDecodeError:
                    datos[clave] = valor
        else:
            bloque.append(linea)
    cerrar()
    return json.dumps({"datos": datos}, ensure_ascii=False) + (sep + resto if sep else "")


class DatosConEtiquetas(dict):
    """Entradas que recibe un LLM simulado: admite la clave interna ('fn.nombre') aunque el modelo vea la
    etiqueta ('nombre', 'resultado_error'), como en braincontext.llm.etiquetas."""

    def _buscar(self, clave: str) -> str | None:
        partes = clave.split(".")
        for n in range(len(partes), 0, -1):
            for candidata in (".".join(partes[-n:]), "_".join(partes[-n:])):
                if dict.__contains__(self, candidata):
                    return candidata
        return None

    def __getitem__(self, clave: str) -> Any:
        encontrada = self._buscar(clave)
        if encontrada is None:
            raise KeyError(clave)
        return dict.__getitem__(self, encontrada)

    def get(self, clave: str, defecto: Any = None) -> Any:  # type: ignore[override]
        encontrada = self._buscar(clave)
        return defecto if encontrada is None else dict.__getitem__(self, encontrada)

    def __contains__(self, clave: object) -> bool:
        return isinstance(clave, str) and self._buscar(clave) is not None


def datos_de(user: str) -> DatosConEtiquetas:
    """Entradas de un mensaje de usuario, tanto en JSON ({"datos": ...}) como en ficha de texto."""
    cuerpo = user.split("\n\nTu respuesta anterior")[0]
    if cuerpo.lstrip().startswith("{"):
        return DatosConEtiquetas(json.loads(cuerpo)["datos"])
    return DatosConEtiquetas(json.loads(ficha_a_json(cuerpo))["datos"])
