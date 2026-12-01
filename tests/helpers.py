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
