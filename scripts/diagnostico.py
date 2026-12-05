"""Diagnóstico de una ejecución de dev_python a partir de su traza (H026).

Reconstruye, de cada ejecución guardada por medir_estrategias.py (rN.json):

- las llamadas al LLM por célula (intentos y respuestas no válidas);
- los rechazos de las herramientas, con su motivo;
- el ciclo de corrección vuelta a vuelta: qué test se eligió, sobre qué se actuó, si se aplicó y qué efecto tuvo;
- los fallos finales.

Uso:
    python scripts/diagnostico.py workspace/m8d/revision_no/r1.json [r2.json ...]
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def _corto(texto: Any, n: int = 110) -> str:
    s = " ".join(str(texto).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _test(nombre: Any) -> str:
    return str(nombre).split(".", 1)[-1] if nombre else "—"


def diagnosticar(ruta: Path) -> str:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    traza: list[dict[str, Any]] = datos.get("trace", [])
    facts: dict[str, Any] = datos.get("facts", {})
    lineas = [f"# {ruta}", ""]

    llamadas: dict[str, Counter] = defaultdict(Counter)
    for e in traza:
        if e.get("kind") == "llm":
            c = llamadas[e["cell"]]
            c["llamadas"] += 1
            c["con reintentos"] += 1 if (e.get("attempts") or 1) > 1 else 0
            c["no válidas"] += 1 if e.get("source") == "error" else 0
    lineas += ["## Llamadas al LLM", "", "| Célula | Llamadas | Con reintentos | No válidas |", "|---|---|---|---|"]
    for celula, c in sorted(llamadas.items(), key=lambda x: -x[1]["llamadas"]):
        lineas.append(f"| {celula} | {c['llamadas']} | {c['con reintentos']} | {c['no válidas']} |")

    rechazos: list[tuple[str, str, str]] = []
    for e in traza:
        v = e.get("value")
        if e.get("kind") == "fact" and isinstance(v, dict) and v.get("ok") is False and v.get("error"):
            rechazos.append((e.get("cell", "?"), e.get("key", "?"), _corto(v["error"])))
    lineas += ["", f"## Rechazos de herramientas ({len(rechazos)})", ""]
    por_motivo = Counter((c, m) for c, _, m in rechazos)
    for (celula, motivo), n in por_motivo.most_common(15):
        lineas.append(f"- {n} × [{celula}] {motivo}")

    lineas += ["", "## Ciclo de corrección", "", "| Vuelta | Tests en verde | Test elegido | Acción | Resultado |", "|---|---|---|---|---|"]
    vuelta = None
    fila: dict[str, str] = {}

    def cerrar() -> None:
        if vuelta is not None:
            lineas.append(f"| {vuelta} | {fila.get('pasan', '?')} | {fila.get('test', '—')} | {fila.get('accion', '—')} | {fila.get('resultado', '—')} |")

    for e in traza:
        k, celula, v = e.get("kind"), e.get("cell"), e.get("value")
        if k == "fact" and e.get("key") == "fase_correccion.iter":
            cerrar()
            vuelta, fila = v, {}
        elif vuelta is None:
            continue
        elif k == "fact" and celula == "corregir" and e.get("key") == "pruebas" and isinstance(v, dict):
            fila["pasan"] = f"{v.get('pasan')}/{v.get('total')}"
        elif k == "fact" and celula == "corregir" and e.get("key") == "fallo" and isinstance(v, dict):
            fila["test"] = _test(v.get("test"))
        elif k == "fact" and e.get("key") == "corregir.obligado" and v:
            fila["obligado"] = str(v)
        elif k == "fire" and celula in ("reparar", "reimplementar", "revertir"):
            fila["accion"] = celula + (f" (obligado: {fila['obligado']})" if fila.get("obligado") not in (None, "cualquiera") else "")
        elif k == "fact" and e.get("key") == "cambio" and isinstance(v, dict):
            fila["resultado"] = ("aplicada" if v.get("ok") else "rechazada: " + _corto(v.get("error"), 80)) + (
                f" [{v.get('objetivo')}]" if v.get("objetivo") else "")
    cerrar()

    pruebas = facts.get("pruebas") or {}
    lineas += ["", f"## Resultado final: {pruebas.get('pasan')}/{pruebas.get('total')} tests en verde", ""]
    for f in pruebas.get("fallos", []):
        lineas.append(f"- {_test(f.get('test'))}: {_corto(str(f.get('mensaje', '')).splitlines()[-1] if f.get('mensaje') else '', 160)}")
    return "\n".join(lineas)


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnóstico de ejecuciones de dev_python (H026).")
    parser.add_argument("rutas", nargs="+", type=Path)
    args = parser.parse_args()
    print("\n\n".join(diagnosticar(r) for r in args.rutas))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
