"""Mide estrategias de tests de dev_python con el plan fijo y varias repeticiones (historia H019, ADR 0024).

Uso:
    python scripts/medir_estrategias.py --context domains/dev_python/ejemplos/descuentos.md \
        --estrategias llm ejemplos --repeticiones 3 --out workspace/medicion

1. Genera el plan una vez (o lo carga con --plan fichero.json) y lo guarda en <out>/plan.json.
2. Por cada estrategia y repetición construye el proyecto en <out>/<estrategia>/r<n>/ partiendo de ese plan
   (entrada 'desde_plan'), con la semilla del LLM = --semilla + n.
3. Guarda cada resultado en JSON y escribe <out>/medicion.md con medias, mínimos y máximos.

Con --comparar-revision (historia H020) no se fija el plan: cada ejecución recorre la red completa
(entrada 'inicio') con estrategia.revision = no / si, para medir el efecto de revisar el plan.

Consola: por defecto muestra las conclusiones, los atascos y los errores en vivo; --trace muestra la traza completa.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

from braincontext import Engine, EngineConfig, OllamaClient, load_domain  # noqa: E402
from comparar_modelos import metrics  # noqa: E402

DOMINIO = REPO / "domains" / "dev_python"
TIPOS_CONSOLA = frozenset({"conclusion", "summary", "stuck", "error"})


def clientes(domain: Any, model: str, roles: dict[str, str], seed: int,
             ventanas: dict[str, int] | None = None) -> tuple[OllamaClient, dict[str, OllamaClient]]:
    default = OllamaClient(model=model, seed=seed)
    contexto = {**domain.contexto, **(ventanas or {})}  # --role-contexto manda sobre domain.json
    por_rol = {
        rol: OllamaClient(model=m, seed=seed, **({"max_tokens": domain.max_tokens[rol]} if rol in domain.max_tokens else {}),
                          **({"num_ctx": contexto[rol]} if rol in contexto else {}))
        for rol, m in roles.items()
    }
    return default, por_rol


def config(trace: bool) -> EngineConfig:
    return EngineConfig(live_trace=True, trace_kinds=None if trace else TIPOS_CONSOLA)


def generar_plan(contexto: str, model: str, roles: dict[str, str], seed: int, trace: bool, extra: dict[str, Any] | None = None,
                 ventanas: dict[str, int] | None = None) -> dict[str, Any]:
    domain = load_domain(DOMINIO, project_root=REPO / "workspace" / ".plan-tmp")
    default, por_rol = clientes(domain, model, roles, seed, ventanas)
    result = Engine(domain, llm=default, llms=por_rol, config=config(trace)).run({"contexto.texto": contexto, **(extra or {})}, entry="fase_plan")
    plan = result.facts.get("plan")
    if not isinstance(plan, dict) or not plan.get("ok"):
        raise SystemExit(f"no se obtuvo un plan válido: {plan.get('errores') if isinstance(plan, dict) else plan}")
    return plan


def resumen(filas: list[dict[str, Any]]) -> dict[str, Any]:
    pct = [f["pct"] for f in filas]
    return {
        "ejecuciones": len(filas),
        "pct_media": round(statistics.mean(pct), 1),
        "pct_min": round(min(pct), 1),
        "pct_max": round(max(pct), 1),
        "pct_desv": round(statistics.pstdev(pct), 1) if len(pct) > 1 else 0.0,
        "tiempo_medio_s": round(statistics.mean(f["tiempo_s"] for f in filas)),
        "llamadas_medias": round(statistics.mean(f["llamadas_llm"] for f in filas), 1),
        "funciones_con_tests": round(statistics.mean(f["tests_escritos"] or 0 for f in filas), 1),
        "atascos": sum(f["atascos"] for f in filas),
        "errores": sum(f["errores"] for f in filas),
    }


def tabla(plan: dict[str, Any] | None, resumenes: dict[str, dict[str, Any]], filas: dict[str, list[dict[str, Any]]]) -> str:
    n_fn = len(plan["funciones"]) if plan else "?"
    cabecera = (f"Plan fijo: paquete `{plan['paquete']}`, {n_fn} funciones en {len(plan['modulos'])} módulos."
                if plan else "Plan variable: cada ejecución genera su propio plan (red completa).")
    lineas = [
        cabecera,
        "",
        "Éxito = % de tests en verde × fracción de funciones con tests (una función sin tests cuenta como no probada).",
        "",
        "| Estrategia | Ejecuciones | Éxito (media) | Mín. | Máx. | Desv. | Funciones con tests | Llamadas LLM | Tiempo medio | Atascos | Errores |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for est, r in resumenes.items():
        lineas.append(
            f"| `{est}` | {r['ejecuciones']} | **{r['pct_media']} %** | {r['pct_min']} % | {r['pct_max']} % | {r['pct_desv']} | "
            f"{r['funciones_con_tests']} | {r['llamadas_medias']} | {r['tiempo_medio_s']} s | {r['atascos']} | {r['errores']} |"
        )
    lineas += ["", "Detalle por ejecución:", "",
               "| Variante | Repetición | Semilla | Funciones | Con tests | Intentos de plan | Problemas de revisión | Tests en verde | Escenarios | Éxito | Tiempo |",
               "|---|---|---|---|---|---|---|---|---|---|---|"]
    for est, fs in filas.items():
        for f in fs:
            lineas.append(f"| `{est}` | {f['repeticion']} | {f['semilla']} | {f['funciones']} | {f['tests_escritos'] or 0} | {f.get('intentos_plan', '—')} | "
                          f"{f.get('problemas_revision', '—')} | {f['tests']} | {f['escenarios']} | {f['pct']} % | {f['tiempo_s']} s |")
    return "\n".join(lineas)


def main() -> int:
    parser = argparse.ArgumentParser(description="Mide estrategias de tests con el plan fijo y varias repeticiones.")
    parser.add_argument("--context", required=True)
    parser.add_argument("--plan", help="plan ya generado (JSON con el resultado de validar_plan); si no, se genera")
    parser.add_argument("--estrategias", nargs="+", default=["llm", "ejemplos"], choices=["llm", "ejemplos"])
    parser.add_argument("--repeticiones", type=int, default=3)
    parser.add_argument("--out", default="workspace/medicion")
    parser.add_argument("--model", default=None, help="modelo por defecto (por omisión, el de domain.json)")
    parser.add_argument("--role-model", action="append", default=[], metavar="ROL=MODELO")
    parser.add_argument("--role-contexto", action="append", default=[], metavar="ROL=TOKENS",
                        help="ventana de contexto (num_ctx) de un rol, en lugar de la de domain.json; p. ej. codigo=8192 para que un modelo grande quepa en la GPU")
    parser.add_argument("--semilla", type=int, default=42)
    parser.add_argument("--set", dest="facts", action="append", default=[], metavar="CLAVE=VALOR",
                        help="fact adicional para todas las ejecuciones (valor JSON si es posible), p. ej. limites.funciones=1")
    parser.add_argument("--trace", action="store_true", help="traza completa en la consola")
    parser.add_argument("--revision", nargs="+", default=["no", "si"], choices=["no", "si"],
                        help="con --comparar-revision: qué variantes ejecutar (por defecto, las dos)")
    parser.add_argument("--comparar-revision", action="store_true",
                        help="red completa con estrategia.revision = no / si (plan variable), en lugar de estrategias de tests")
    args = parser.parse_args()

    out = Path(args.out).resolve()
    if out.exists() and any(p.name != "plan.json" for p in out.iterdir()):
        print(f"{out} ya tiene resultados; bórralo o usa otro --out", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    contexto = Path(args.context).read_text(encoding="utf-8")
    extra: dict[str, Any] = {}
    for item in args.facts:
        clave, valor = item.split("=", 1)
        try:
            extra[clave] = json.loads(valor)
        except json.JSONDecodeError:
            extra[clave] = valor
    args.model = args.model or load_domain(DOMINIO).model
    roles = {**load_domain(DOMINIO).models, **dict(r.split("=", 1) for r in args.role_model)}
    ventanas = {rol: int(n) for rol, n in (r.split("=", 1) for r in args.role_contexto)}

    plan: dict[str, Any] | None = None
    if args.comparar_revision:
        variantes = [(f"revision_{v}", {"estrategia.revision": v, "estrategia.tests": "llm"}, "inicio") for v in args.revision]
        print("== Plan variable: cada ejecución planifica de nuevo (con y sin revisión)", flush=True)
    else:
        if args.plan:
            plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
            print(f"== Plan cargado de {args.plan}", flush=True)
        else:
            print(f"== Generando el plan (semilla {args.semilla}) …", flush=True)
            plan = generar_plan(contexto, args.model, roles, args.semilla, args.trace, extra, ventanas)
        (out / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"== Plan fijo: {plan['paquete']}, {len(plan['funciones'])} funciones: {[f['nombre'] for f in plan['funciones']]}", flush=True)
        variantes = [(e, {"plan": plan, "estrategia.tests": e}, "desde_plan") for e in args.estrategias]

    filas: dict[str, list[dict[str, Any]]] = {nombre: [] for nombre, _, _ in variantes}
    for nombre, facts, entrada in variantes:
        for r in range(1, args.repeticiones + 1):
            seed = args.semilla + r
            project = out / nombre / f"r{r}"
            domain = load_domain(DOMINIO, project_root=project)
            project.mkdir(parents=True, exist_ok=True)
            default, por_rol = clientes(domain, args.model, roles, seed, ventanas)
            print(f"\n== [{nombre}] repetición {r}/{args.repeticiones} (semilla {seed}) en {project}", flush=True)
            inicio = time.monotonic()
            result = Engine(domain, llm=default, llms=por_rol, config=config(args.trace)).run(
                {"contexto.texto": contexto, **extra, **facts}, entry=entrada
            )
            m = metrics(result, time.monotonic() - inicio)
            pasan, total = (int(x) for x in m["tests"].split("/"))
            cobertura = (m["tests_escritos"] or 0) / m["funciones"] if m["funciones"] else 0.0
            fila = {
                **m, "estrategia": nombre, "repeticion": r, "semilla": seed,
                # éxito efectivo: una función sin tests cuenta como no probada (no se puede dar por buena)
                "pct": round(100 * pasan / total * cobertura, 1) if total else 0.0,
                "pct_verde": round(100 * pasan / total, 1) if total else 0.0,
                "intentos_plan": result.facts.get("fase_plan.loop.iteraciones"),
                "problemas_revision": len(result.facts.get("revision.problemas") or []),
            }
            filas[nombre].append(fila)
            (out / nombre / f"r{r}.json").write_text(json.dumps(result.to_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            print(f"== [{nombre}] r{r}: {m['tests']} tests en verde, {m['tests_escritos'] or 0}/{m['funciones']} funciones con tests"
                  f"{' (sin tests: ' + ', '.join(m['sin_tests']) + ')' if m['sin_tests'] else ''}, escenarios {m['escenarios']}: éxito {fila['pct']} %, "
                  f"{fila['intentos_plan'] or '-'} intentos de plan, en {m['tiempo_s']} s (cargando modelos {m['carga_modelos_s']} s; "
                  f"prompt más largo {m['tokens_prompt_max']} tokens{', ' + str(m['ventana_justa']) + ' llamadas que no caben en la ventana' if m['ventana_justa'] else ''}"
                  f"{', ' + str(m['respuestas_cortadas']) + ' respuestas cortadas por max_tokens' if m['respuestas_cortadas'] else ''})", flush=True)

    resumenes = {e: resumen(fs) for e, fs in filas.items() if fs}
    md = tabla(plan, resumenes, filas)
    (out / "medicion.md").write_text(md + "\n", encoding="utf-8")
    (out / "medicion.json").write_text(json.dumps({"resumen": resumenes, "ejecuciones": filas}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
