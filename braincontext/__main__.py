"""CLI: python -m braincontext <dominio> [opciones]"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .engine import Engine, EngineConfig, dumps_result
from .llm import LlmCache, OllamaClient
from .spec import SpecError, load_domain


def _parse_fact(raw: str) -> tuple[str, Any]:
    if "=" not in raw:
        raise argparse.ArgumentTypeError(f"usa clave=valor, recibido: {raw}")
    key, value = raw.split("=", 1)
    try:
        return key.strip(), json.loads(value)
    except json.JSONDecodeError:
        return key.strip(), value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="braincontext", description="Ejecuta una red de células de un dominio.")
    parser.add_argument("domain", help="directorio del dominio (contiene domain.json y cells/)")
    parser.add_argument("--set", dest="facts", action="append", type=_parse_fact, default=[], metavar="CLAVE=VALOR",
                        help="fact inicial (el valor se interpreta como JSON si es posible); repetible")
    parser.add_argument("--entry", help="célula de entrada (por defecto la de domain.json)")
    parser.add_argument("--model", default="qwen2.5:7b", help="modelo de Ollama para células llm")
    parser.add_argument("--ollama-url", default="http://localhost:11434/api/chat")
    parser.add_argument("--no-cache", action="store_true", help="no leer ni escribir la caché de respuestas del LLM")
    parser.add_argument("--trace", action="store_true", help="mostrar la traza en vivo")
    parser.add_argument("--json", action="store_true", help="imprimir el resultado completo en JSON")
    parser.add_argument("--validate", action="store_true", help="solo validar la red y listar células y herramientas")
    args = parser.parse_args(argv)

    try:
        domain = load_domain(args.domain)
    except SpecError as exc:
        print(exc, file=sys.stderr)
        return 2

    if args.validate:
        print(f"Dominio '{domain.name}' válido: {len(domain.cells)} células, entrada '{domain.entry}'.")
        for cell in domain.cells.values():
            kinds = [k for k, v in (("sense", cell.sense), ("llm", cell.llm), ("checks", cell.checks), ("edges", cell.edges)) if v]
            print(f"  - {cell.id}: {', '.join(kinds) or 'solo conclusión'}")
        print("Herramientas:", ", ".join(domain.tools.names()))
        return 0

    llm = OllamaClient(model=args.model, url=args.ollama_url) if domain.uses_llm else None
    cache = LlmCache(None if args.no_cache else domain.root / ".brain_cache" / "llm.json")
    engine = Engine(domain, llm=llm, cache=cache, config=EngineConfig(live_trace=args.trace))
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
