"""Interpretación con LLM: salida por esquema, validación, reintentos y caché (ADR 0005)."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol

from .spec import LlmSpec


class LLMClient(Protocol):
    model: str

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> str:
        """Devuelve el texto bruto de la respuesta (se espera JSON)."""


@dataclass
class OllamaClient:
    model: str = "qwen2.5:7b"
    url: str = "http://localhost:11434/api/chat"
    temperature: float = 0.0
    seed: int | None = 42
    timeout_sec: int = 300
    max_tokens: int = 2048  # corta generaciones desbocadas (frecuentes en modelos pequeños con salida JSON)
    # Modo de razonamiento previo de modelos como qwen3: con salida JSON y num_predict limitado
    # agota los tokens pensando y devuelve el contenido vacío. La red ya da el razonamiento por pasos.
    think: bool = False

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> str:
        options: dict[str, Any] = {"temperature": self.temperature, "num_predict": self.max_tokens}
        if self.seed is not None:
            options["seed"] = self.seed
        body = {
            "model": self.model,
            "stream": False,
            "format": schema,  # salida estructurada de Ollama
            "think": self.think,
            "options": options,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            raise LLMTransportError(f"Ollama ({self.url}): {exc}") from exc
        return str(data.get("message", {}).get("content", ""))


class LLMTransportError(RuntimeError):
    """Fallo de comunicación con el LLM (timeout, conexión). Cuenta como intento fallido, no tumba la red."""


class LlmCache:
    """Caché en disco de respuestas válidas: misma entrada -> misma salida."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self._data: dict[str, Any] | None = None

    def _load(self) -> dict[str, Any]:
        if self._data is None:
            self._data = {}
            if self.path is not None and self.path.is_file():
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
        return self._data

    def get(self, key: str) -> dict[str, Any] | None:
        if self.path is None:
            return None
        entry = self._load().get(key)
        return entry["output"] if entry else None

    def put(self, key: str, output: dict[str, Any], meta: dict[str, Any]) -> None:
        if self.path is None:
            return
        data = self._load()
        data[key] = {"output": output, **meta}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp, self.path)


def _complete_schema(schema: Mapping[str, Any]) -> dict[str, Any]:
    """Los objetos anidados exigen todas sus propiedades salvo que digan lo contrario."""
    out = dict(schema)
    if "properties" in out:
        out["properties"] = {k: _complete_schema(v) for k, v in out["properties"].items()}
        out.setdefault("required", list(out["properties"]))
        out.setdefault("type", "object")
    if "items" in out:
        out["items"] = _complete_schema(out["items"])
    return out


def build_schema(output: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    props = {k: _complete_schema(v) for k, v in output.items()}
    return {"type": "object", "properties": props, "required": list(output), "additionalProperties": False}


def collect_inputs(keys: list[str], facts: Mapping[str, Any]) -> dict[str, Any]:
    """Facts que ve el LLM. `prefijo.*` incluye el objeto `prefijo` o, si no existe, sus claves hijas (ADR 0009)."""
    inputs: dict[str, Any] = {}
    for key in keys:
        if key.endswith(".*"):
            prefix = key[:-2]
            if isinstance(facts.get(prefix), dict):
                inputs[prefix] = facts[prefix]
                continue
            for k in sorted(facts):
                if k.startswith(prefix + ".") and not isinstance(facts[k], dict):
                    inputs[k] = facts[k]
        else:
            inputs[key] = facts.get(key)
    return inputs


_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "null": lambda v: v is None,
}


def validate(value: Any, schema: Mapping[str, Any], path: str = "$") -> list[str]:
    """Validador mínimo: type, enum, minimum, maximum, items, properties/required/additionalProperties."""
    errors: list[str] = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} no está en {schema['enum']}")
        return errors
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_TYPE_CHECKS[t](value) for t in types):
            errors.append(f"{path}: se esperaba {'/'.join(types)}, recibido {type(value).__name__}")
            return errors
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} < mínimo {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} > máximo {schema['maximum']}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: {len(value)} elementos < mínimo {schema['minItems']}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: {len(value)} elementos > máximo {schema['maxItems']}")
        if "items" in schema:
            for i, item in enumerate(value):
                errors.extend(validate(item, schema["items"], f"{path}[{i}]"))
    if isinstance(value, dict) and "properties" in schema:
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}.{key}: obligatorio")
        for key, item in value.items():
            if key in schema["properties"]:
                errors.extend(validate(item, schema["properties"][key], f"{path}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}.{key}: propiedad no permitida")
    return errors


@dataclass
class Interpretation:
    output: dict[str, Any] | None
    source: str  # "cache" | "llm" | "error"
    attempts: int
    errors: list[str]


def interpret(
    cell_id: str,
    spec: LlmSpec,
    facts: Mapping[str, Any],
    client: LLMClient,
    cache: LlmCache,
) -> Interpretation:
    inputs = collect_inputs(spec.inputs, facts)
    schema = build_schema(spec.output)
    key_material = json.dumps(
        {"model": client.model, "instructions": spec.instructions, "rules": spec.rules, "schema": schema, "inputs": inputs},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    cache_key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()

    cached = cache.get(cache_key)
    if cached is not None:
        return Interpretation(cached, "cache", 0, [])

    system = (
        "Eres una célula de interpretación dentro de una red de células contextuales.\n"
        "Tu única tarea es la indicada en INSTRUCCIONES, usando solo los DATOS recibidos.\n"
        "Responde únicamente con un objeto JSON que cumpla exactamente el esquema pedido.\n\n"
        f"INSTRUCCIONES:\n{spec.instructions}\n\n"
        + ("TU RESPUESTA SE VALIDARÁ CON ESTAS REGLAS:\n" + "\n".join(f"- {r}" for r in spec.rules) + "\n\n" if spec.rules else "")
        + f"ESQUEMA DE SALIDA:\n{json.dumps(schema, ensure_ascii=False)}"
    )
    errors: list[str] = []
    for attempt in range(1, spec.max_retries + 2):
        user = json.dumps({"datos": inputs}, ensure_ascii=False, indent=2, default=str)
        if errors:
            user += "\n\nTu respuesta anterior no era válida:\n" + "\n".join(errors)
        try:
            raw = client.complete_json(system, user, schema)
        except (LLMTransportError, TimeoutError, ConnectionError) as exc:
            errors = [f"$: fallo de comunicación con el LLM: {exc}"]
            continue
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            errors = [f"$: no es JSON válido: {raw[:200]}"]
            continue
        errors = validate(value, schema)
        if not errors:
            cache.put(cache_key, value, {"cell": cell_id, "model": client.model, "inputs": inputs})
            return Interpretation(value, "llm", attempt, [])
    return Interpretation(None, "error", spec.max_retries + 1, errors)
