"""CLI: python -m braincontext <dominio> [opciones]"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .engine import Engine, EngineConfig, dumps_result
from .llm import LlmCache, OllamaClient
from .spec import SpecError, load_domain


def _parse_fact(raw: str) -> tuple[str, Any]:
    if "=" not in raw:
        raise argparse.ArgumentTypeError(f"usa clave=valor, recibido: {raw}")
    key, value = raw.split("=", 1)
    if value.startswith("@"):
        try:
            return key.strip(), Path(value[1:]).read_text(encoding="utf-8")
        except OSError as exc:
            raise argparse.ArgumentTypeError(f"no se pudo leer {value[1:]}: {exc}") from exc
    try:
        return key.strip(), json.loads(value)
    except json.JSONDecodeError:
        return key.strip(), value


def _parse_role(raw: str) -> tuple[str, str]:
    if "=" not in raw:
        raise argparse.ArgumentTypeError(f"usa rol=modelo, recibido: {raw}")
    role, model = raw.split("=", 1)
    return role.strip(), model.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="braincontext", description="Ejecuta una red de células de un dominio.")
    parser.add_argument("domain", help="directorio del dominio (contiene domain.json y cells/)")
    parser.add_argument("--set", dest="facts", action="append", type=_parse_fact, default=[], metavar="CLAVE=VALOR",
                        help="fact inicial (JSON si es posible; '@ruta' carga el contenido de un fichero); repetible")
    parser.add_argument("--entry", help="célula de entrada (por defecto la de domain.json)")
    parser.add_argument("--project-root", help="directorio del proyecto sobre el que trabaja la red (sustituye al de domain.json)")
    parser.add_argument("--model", help="modelo de Ollama para células llm (por defecto el de domain.json o qwen2.5:7b)")
    parser.add_argument("--role-model", dest="role_models", action="append", type=_parse_role, default=[], metavar="ROL=MODELO",
                        help="modelo para un rol declarado en domain.json (models); repetible")
    parser.add_argument("--ollama-url", default="http://localhost:11434/api/chat")
    parser.add_argument("--no-cache", action="store_true", help="no leer ni escribir la caché de respuestas del LLM")
    parser.add_argument("--trace", action="store_true", help="mostrar la traza en vivo")
    parser.add_argument("--json", action="store_true", help="imprimir el resultado completo en JSON")
    parser.add_argument("--validate", action="store_true", help="solo validar la red y listar células y herramientas")
    args = parser.parse_args(argv)

    try:
        domain = load_domain(args.domain, project_root=args.project_root)
    except SpecError as exc:
        print(exc, file=sys.stderr)
        return 2

    if args.validate:
        print(f"Dominio '{domain.name}' válido: {len(domain.cells)} células, entrada '{domain.entry}'.")
        for cell in domain.cells.values():
            kinds = [k for k, v in (("sense", cell.sense), ("llm", cell.llm), ("checks", cell.checks), ("writes", cell.writes), ("act", cell.act), ("foreach", cell.foreach), ("loop", cell.loop), ("edges", cell.edges)) if v]
            print(f"  - {cell.id}: {', '.join(kinds) or 'solo conclusión'}")
        print("Herramientas:", ", ".join(domain.tools.names()))
        granted = [p for p, v in domain.permissions.items() if v]
        print("Permisos:", ", ".join(granted) or "ninguno (solo lectura)")
        return 0

    if domain.permissions.get("write") or domain.permissions.get("exec"):
        domain.project_root.mkdir(parents=True, exist_ok=True)
    model = args.model or domain.model or "qwen2.5:7b"
    role_models = {**domain.models, **dict(args.role_models)}
    unknown_roles = sorted(set(dict(args.role_models)) - set(domain.models))
    if unknown_roles:
        print(f"roles desconocidos {unknown_roles}; el dominio declara {sorted(domain.models)}", file=sys.stderr)
        return 2
    clients: dict[tuple[str, int | None], OllamaClient] = {}

    def client_for(name: str, max_tokens: int | None = None, num_ctx: int | None = None) -> OllamaClient:
        key = (name, max_tokens, num_ctx)
        if key not in clients:
            clients[key] = OllamaClient(model=name, url=args.ollama_url, num_ctx=num_ctx, **({"max_tokens": max_tokens} if max_tokens else {}))
        return clients[key]

    llm = client_for(model) if domain.uses_llm else None
    llms = {role: client_for(m, domain.max_tokens.get(role), domain.contexto.get(role)) for role, m in role_models.items()} if domain.uses_llm else {}
    cache = LlmCache(None if args.no_cache else domain.root / ".brain_cache" / "llm.json")
    engine = Engine(domain, llm=llm, cache=cache, config=EngineConfig(live_trace=args.trace), llms=llms)
    result = engine.run(dict(args.facts), entry=args.entry)

    if args.json:
        print(dumps_result(result))
    else:
        if args.trace:
            print()
        print(result.report())
        if result.errors:
            print("\nErrores:", file=sys.stderr)
            for err in result.errors:
                print(f"  - {err}", file=sys.stderr)
    return 1 if result.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
