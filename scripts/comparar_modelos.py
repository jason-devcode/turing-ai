"""Compara modelos construyendo el mismo proyecto con dev_python (historia H008).

Uso:
    python scripts/comparar_modelos.py --context domains/dev_python/ejemplos/descuentos.md \
        --models qwen2.5-coder:7b qwen2.5:3b --out workspace/comparativa

Cada modelo construye en <out>/<modelo>/ y guarda su resultado completo en <out>/<modelo>.json.
Al final imprime una tabla Markdown con las métricas y la guarda en <out>/comparativa.md.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from braincontext import Engine, EngineConfig, LlmCache, OllamaClient, load_domain  # noqa: E402
from braincontext.engine import RunResult  # noqa: E402


def slug(model: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", model).strip("-")


def metrics(result: RunResult, seconds: float) -> dict[str, Any]:
    llm_events = [e for e in result.trace if e["kind"] == "llm"]
    calls = sum(e["attempts"] for e in llm_events)
    invalid = sum(e["attempts"] - 1 for e in llm_events if e["source"] == "llm") + sum(e["attempts"] for e in llm_events if e["source"] == "error")
    rejected = sum(
        1 for e in result.trace
        if e["kind"] == "fact" and str(e.get("origin", "")).startswith("act:")
        and isinstance(e.get("value"), dict) and e["value"].get("ok") is False
    )
    f = result.facts
    funciones = len(f.get("plan.funciones") or [])
    return {
        "tiempo_s": round(seconds),
        "llamadas_llm": calls,
        "desde_cache": sum(1 for e in llm_events if e["source"] == "cache"),
        "respuestas_invalidas": invalid,
        "propuestas_rechazadas": rejected,
        "atascos": sum(1 for e in result.trace if e["kind"] == "stuck"),
        "plan_valido": bool(f.get("plan.ok")),
        "funciones": funciones,
        "tests_escritos": f.get("tests.escritos"),
        "sin_tests": list(f.get("tests.sin_tests") or []),
        "escenarios": _escenarios(f),
        # H026: tokens y tiempo de carga de los modelos
        "tokens_prompt_max": max((e.get("tokens_prompt") or 0 for e in llm_events), default=0),
        "ventana_justa": sum(1 for e in llm_events if e.get("ventana_justa")),
        "respuestas_cortadas": sum(1 for e in llm_events if e.get("respuesta_cortada")),
        "carga_modelos_s": round(sum(e.get("carga_s") or 0 for e in llm_events)),
        "implementadas": f.get("impl.hechas"),
        "tests": f"{f.get('pruebas.pasan', 0)}/{f.get('pruebas.total', 0)}",
        "vueltas_correccion": f.get("fase_correccion.loop.iteraciones"),
        "reglas_generadas": len(f.get("red.reglas") or []),
        "red_valida": bool(f.get("red.ok")),
        "errores": len(result.errors),
    }


def _escenarios(f: dict) -> str:
    """ADR 0033: escenarios del usuario cumplidos / comprobados ('—' si no hay; 'sin comprobar' si no se tradujeron)."""
    if f.get("escenarios.sin_comprobar"):
        return "sin comprobar"
    tests = [t for t in (f.get("pruebas.tests") or []) if ".test_escenarios." in t]
    if not tests:
        return "—"
    fallan = {x["test"] for x in (f.get("pruebas.fallos") or []) if ".test_escenarios." in x["test"]}
    return f"{len(tests) - len(fallan)}/{len(tests)}"


LABELS = {
    "tiempo_s": "Tiempo (s)",
    "llamadas_llm": "Llamadas al LLM",
    "desde_cache": "Respuestas desde caché",
    "respuestas_invalidas": "Respuestas inválidas (JSON/esquema)",
    "propuestas_rechazadas": "Propuestas rechazadas por herramientas",
    "atascos": "Atascos detectados",
    "plan_valido": "Plan válido",
    "funciones": "Funciones en el plan",
    "tests_escritos": "Funciones con tests",
    "sin_tests": "Funciones sin tests",
    "escenarios": "Escenarios del usuario cumplidos",
    "tokens_prompt_max": "Tokens del prompt más largo",
    "ventana_justa": "Llamadas que no caben en la ventana",
    "respuestas_cortadas": "Respuestas cortadas por max_tokens",
    "carga_modelos_s": "Tiempo cargando modelos (s)",
    "implementadas": "Funciones implementadas",
    "tests": "Tests en verde",
    "vueltas_correccion": "Vueltas de corrección",
    "reglas_generadas": "Reglas de negocio generadas",
    "red_valida": "Red de negocio válida",
    "errores": "Errores registrados",
    "por_modelo": "Llamadas por modelo",
}


def table(rows: dict[str, dict[str, Any]]) -> str:
    models = list(rows)
    lines = ["| Métrica | " + " | ".join(f"`{m}`" for m in models) + " |", "|---|" + "---|" * len(models)]
    for key, label in LABELS.items():
        cells = []
        for m in models:
            v = rows[m].get(key)
            cells.append("sí" if v is True else "no" if v is False else "—" if v is None else str(v))
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compara modelos con el dominio dev_python.")
    parser.add_argument("--context", required=True, help="fichero de contexto (requisitos)")
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--out", default="workspace/comparativa")
    parser.add_argument("--no-cache", action="store_true", help="no reutilizar respuestas cacheadas (mide el coste real)")
    parser.add_argument("--trace", action="store_true", help="mostrar la traza en vivo en la consola")
    parser.add_argument("--role-model", action="append", default=[], metavar="ROL=MODELO",
                        help="modelo de un rol (p. ej. lenguaje=qwen2.5:3b); se aplica a todas las ejecuciones")
    args = parser.parse_args()

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    contexto = Path(args.context).read_text(encoding="utf-8")
    rows: dict[str, dict[str, Any]] = {}
    for model in args.models:
        project = out / slug(model)
        if project.exists() and any(project.iterdir()):
            print(f"[{model}] {project} ya existe; bórralo o usa otro --out", file=sys.stderr)
            return 2
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        project.mkdir(parents=True, exist_ok=True)
        cache = LlmCache(None if args.no_cache else domain.root / ".brain_cache" / "llm.json")
        roles = {**domain.models, **dict(r.split("=", 1) for r in args.role_model)}
        default_client = OllamaClient(model=model)
        role_clients = {r: OllamaClient(model=m, **({"max_tokens": domain.max_tokens[r]} if r in domain.max_tokens else {}),
                                        **({"num_ctx": domain.contexto[r]} if r in domain.contexto else {})) for r, m in roles.items()}
        clients = {model: default_client, **{c.model: c for c in role_clients.values()}}
        engine = Engine(domain, llm=default_client, cache=cache, config=EngineConfig(live_trace=args.trace), llms=role_clients)
        label = model + "".join(f" {r}={m}" for r, m in sorted(roles.items()))
        print(f"[{model}] roles: {roles} max_tokens: {domain.max_tokens}", flush=True)
        print(f"[{model}] construyendo en {project} …", flush=True)
        start = time.monotonic()
        result = engine.run({"contexto.texto": contexto})
        rows[label] = metrics(result, time.monotonic() - start)
        rows[label]["por_modelo"] = {m: sum(e["attempts"] for e in result.trace if e["kind"] == "llm" and e.get("model") == m) for m in clients}
        (out / f"{slug(model)}.json").write_text(json.dumps(result.to_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(f"[{model}] {result.conclusions[-1].text if result.conclusions else 'sin conclusiones'}", flush=True)

    md = table(rows)
    (out / "comparativa.md").write_text(md + "\n", encoding="utf-8")
    print("\n" + md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
