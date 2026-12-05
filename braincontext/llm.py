"""Interpretación con LLM: salida por esquema, validación, reintentos y caché (ADR 0005)."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
import tempfile
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Protocol

from .spec import LlmSpec


class LLMClient(Protocol):
    model: str

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> str:
        """Devuelve el texto bruto de la respuesta (se espera JSON)."""

    def complete_text(self, system: str, user: str) -> str:
        """Devuelve el texto bruto de la respuesta, sin formato impuesto (ADR 0031: código como texto)."""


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
    num_ctx: int | None = None  # H026: ventana de contexto (por defecto, la de Ollama: 4096)
    keep_alive: str = "30m"  # ADR 0039: mantener el modelo cargado entre llamadas
    ultimo_uso: dict[str, Any] = field(default_factory=dict, compare=False)  # tokens y tiempos de la última llamada

    def cliente_para(self, **cambios: Any) -> "OllamaClient":
        return dataclasses.replace(self, **cambios)

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> str:
        return self._chat(system, user, schema)

    def complete_text(self, system: str, user: str) -> str:
        return self._chat(system, user, None)

    def _chat(self, system: str, user: str, schema: dict[str, Any] | None) -> str:
        options: dict[str, Any] = {"temperature": self.temperature, "num_predict": self.max_tokens}
        if self.seed is not None:
            options["seed"] = self.seed
        if self.num_ctx:
            options["num_ctx"] = self.num_ctx
        body: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "think": self.think,
            "keep_alive": self.keep_alive,
            "options": options,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if schema is not None:
            body["format"] = schema  # salida estructurada de Ollama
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
        ventana = self.num_ctx or VENTANA_OLLAMA
        prompt = int(data.get("prompt_eval_count") or 0)
        self.ultimo_uso = {
            "tokens_prompt": prompt,
            "tokens_respuesta": int(data.get("eval_count") or 0),
            "ventana": ventana,
            "ventana_justa": prompt + self.max_tokens > ventana,  # el prompt más la respuesta máxima no caben
            "respuesta_cortada": data.get("done_reason") == "length",  # se paró en max_tokens: la respuesta está incompleta
            "carga_s": round((data.get("load_duration") or 0) / 1e9, 2),
            "total_s": round((data.get("total_duration") or 0) / 1e9, 2),
        }
        return str(data.get("message", {}).get("content", ""))


VENTANA_OLLAMA = 4096  # num_ctx por defecto de Ollama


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


def resolver_enums(schema: Any, facts: Mapping[str, Any]) -> Any:
    """`{"enum_from": "clave"}` → `{"enum": <lista del fact>}`: opciones que solo se conocen al ejecutar (por ejemplo,
    los nombres de las funciones del plan). La salida por esquema de Ollama obliga al modelo a elegir una de ellas."""
    if isinstance(schema, dict):
        out = {k: resolver_enums(v, facts) for k, v in schema.items() if k != "enum_from"}
        if "enum_from" in schema:
            valores = facts.get(schema["enum_from"])
            out["enum"] = [v for v in valores if isinstance(v, (str, int, float))] if isinstance(valores, list) and valores else [""]
            out.setdefault("type", "string")
        return out
    if isinstance(schema, list):
        return [resolver_enums(v, facts) for v in schema]
    return schema


def build_schema(output: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    """ADR 0041: un campo con "opcional": true no es obligatorio (por ejemplo, metadatos que el motor decide por el
    contenido); si falta, vale None."""
    props = {k: _complete_schema({c: x for c, x in v.items() if c != "opcional"}) for k, v in output.items()}
    requeridos = [k for k, v in output.items() if not v.get("opcional")]
    return {"type": "object", "properties": props, "required": requeridos, "additionalProperties": False}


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
    "code": lambda v: isinstance(v, str) and bool(v.strip()),  # ADR 0031: bloque de código (texto)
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
    uso: dict[str, Any] = field(default_factory=dict)  # tokens y tiempos de la última llamada (H026)


def variante_de_cliente(client: LLMClient, temperatura: float | None, desplazamiento: int) -> LLMClient:
    """ADR 0038: el mismo cliente con otra temperatura y otra semilla (si es un cliente con esos parámetros)."""
    if temperatura is None or not dataclasses.is_dataclass(client) or not hasattr(client, "temperature"):
        return client
    semilla = getattr(client, "seed", None)
    return dataclasses.replace(client, temperature=temperatura, seed=(semilla or 0) + desplazamiento)  # type: ignore[type-var]


def interpret(
    cell_id: str,
    spec: LlmSpec,
    facts: Mapping[str, Any],
    client: LLMClient,
    cache: LlmCache,
    variante: int = 0,
) -> Interpretation:
    """variante > 0 (ADR 0038): un reintento o un candidato extra; con spec.explorar usa esa temperatura y otra semilla."""
    if variante and spec.explorar is not None:
        client = variante_de_cliente(client, spec.explorar, variante)
    inputs = collect_inputs(spec.inputs, facts)
    schema = build_schema(resolver_enums(spec.output, facts))
    key_material = json.dumps(
        {"model": client.model, "instructions": spec.instructions, "rules": spec.rules, "schema": schema, "inputs": inputs,
         **({"variante": variante} if variante and spec.explorar is not None else {})},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    cache_key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()

    cached = cache.get(cache_key)
    if cached is not None:
        return Interpretation(cached, "cache", 0, [])

    campo_codigo = codigo_de_salida(spec.output)
    if campo_codigo:
        return _interpret_text(cell_id, spec, inputs, schema, campo_codigo, client, cache, cache_key)
    system = (
        "Eres una célula de interpretación dentro de una red de células contextuales.\n"
        "Tu única tarea es la indicada en INSTRUCCIONES, usando solo los DATOS recibidos.\n"
        "Responde únicamente con un objeto JSON que cumpla exactamente el esquema pedido.\n\n"
        f"INSTRUCCIONES:\n{spec.instructions}\n\n"
        + ("TU RESPUESTA SE VALIDARÁ CON ESTAS REGLAS:\n" + "\n".join(f"- {r}" for r in spec.rules) + "\n\n" if spec.rules else "")
        + f"ESQUEMA DE SALIDA:\n{json.dumps(schema, ensure_ascii=False)}"
    )
    errors: list[str] = []
    uso: dict[str, Any] = {}
    for attempt in range(1, spec.max_retries + 2):
        user = json.dumps({"datos": inputs}, ensure_ascii=False, indent=2, default=str)
        if errors:
            user += "\n\nTu respuesta anterior no era válida:\n" + "\n".join(errors)
        try:
            raw = client.complete_json(system, user, schema)
            uso = dict(getattr(client, "ultimo_uso", None) or {})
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
            return Interpretation(value, "llm", attempt, [], uso)
    return Interpretation(None, "error", spec.max_retries + 1, errors, uso)


# --- ADR 0031: el código viaja como texto, no dentro de JSON -------------------------------

_BLOQUE = re.compile(r"```[ \t]*([\w+-]*)[ \t]*\n(.*?)```", re.S)
_LINEA_CAMPO = re.compile(r"^\s*[-*]?\s*\**([A-Za-z_]\w*)\**\s*:\s*(.*?)\s*$")


def codigo_de_salida(output: Mapping[str, dict[str, Any]]) -> str | None:
    """Nombre del campo de salida de tipo 'code', si la célula tiene uno."""
    return next((k for k, v in output.items() if isinstance(v, dict) and v.get("type") == "code"), None)


def _describir_campo(nombre: str, schema: Mapping[str, Any]) -> str:
    opcional = " (opcional)" if schema.get("opcional") else ""
    if "enum" in schema:
        return f"{nombre}: uno de {' | '.join(map(str, schema['enum']))}{opcional}"
    return f"{nombre}: {schema.get('description') or schema.get('type', 'texto')} (en una sola línea){opcional}"


def _formato_texto(output: Mapping[str, dict[str, Any]], campo_codigo: str) -> str:
    lenguaje = output[campo_codigo].get("language", "python")
    metadatos = [k for k in output if k != campo_codigo]
    partes = ["FORMATO DE RESPUESTA (texto, no JSON):"]
    if metadatos:
        partes.append("Primero, una línea por cada uno de estos campos, con la forma 'campo: valor':")
        partes += [f"- {_describir_campo(k, output[k])}" for k in metadatos]
        partes.append(f"Después, un único bloque ```{lenguaje} con el código ({campo_codigo}).")
    else:
        partes.append(f"Solo un bloque ```{lenguaje} con el código ({campo_codigo}), sin JSON.")
    return "\n".join(partes)


def _valor(texto: str, schema: Mapping[str, Any]) -> Any:
    tipos = schema.get("type") if isinstance(schema.get("type"), list) else [schema.get("type")]
    texto = texto.strip().strip("`'\"")
    if "boolean" in tipos and texto.lower() in {"true", "false", "sí", "si", "no"}:
        return texto.lower() in {"true", "sí", "si"}
    if ("number" in tipos or "integer" in tipos) and re.fullmatch(r"-?\d+(\.\d+)?", texto):
        return int(texto) if "integer" in tipos and "." not in texto else float(texto)
    return texto


def _plano(texto: str) -> str:
    """Minúsculas y sin tildes: 'Implementación' → 'implementacion' (ADR 0041)."""
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii").strip().lower()


def parse_text_response(raw: str, output: Mapping[str, dict[str, Any]], campo_codigo: str) -> tuple[dict[str, Any], list[str]]:
    """Separa los metadatos ('campo: valor') del bloque de código. Devuelve (valor, errores). ADR 0041: los nombres de
    campo se reconocen sin distinguir mayúsculas ni tildes, y los valores de un enum se comparan normalizados."""
    m = _BLOQUE.search(raw)
    if not m:
        return {}, [f"$.{campo_codigo}: falta el bloque de código (```{output[campo_codigo].get('language', 'python')} ... ```)"]
    value: dict[str, Any] = {campo_codigo: m.group(2).strip("\n") + "\n"}
    campos = {_plano(k): k for k in output if k != campo_codigo}
    for linea in raw[: m.start()].splitlines():
        lm = _LINEA_CAMPO.match(linea)
        campo = campos.get(_plano(lm.group(1))) if lm else None
        if campo and campo not in value:
            v = _valor(lm.group(2), output[campo])
            opciones = output[campo].get("enum")
            if isinstance(opciones, list) and isinstance(v, str):
                v = next((o for o in opciones if _plano(o) == _plano(v)), v)
            value[campo] = v
    return value, []


def etiquetas(claves: list[str]) -> dict[str, str]:
    """Etiqueta legible de cada clave de fact: su último segmento ('fn.nombre' → 'nombre'); si dos coinciden,
    los dos últimos unidos con '_' ('cambio.error' → 'cambio_error'). Así el modelo nunca ve claves internas
    con puntos, que parecen rutas de atributos de Python y acaba copiando al código (fn.X, datos.fn.X)."""
    def corta(clave: str, n: int) -> str:
        return "_".join(clave.split(".")[-n:])
    out: dict[str, str] = {}
    for clave in claves:
        n = 1
        while n < len(clave.split(".")) and sum(corta(c, n) == corta(clave, n) for c in claves) > 1:
            n += 1
        out[clave] = corta(clave, n)
    return out


def _con_etiquetas(texto: str, mapa: Mapping[str, str]) -> str:
    """Sustituye en las instrucciones las claves de fact por sus etiquetas (las más largas primero)."""
    for clave in sorted(mapa, key=len, reverse=True):
        texto = re.sub(rf"(?<![\w.]){re.escape(clave)}(?![\w])", mapa[clave], texto)
    return texto


def ficha_de_datos(inputs: Mapping[str, Any]) -> str:
    """Entradas de una célula de código como ficha legible: etiquetas en lenguaje natural, sin objeto raíz
    ('datos') ni claves con puntos que el modelo copie al código como si fueran variables."""
    mapa = etiquetas(list(inputs))
    lineas = ["DATOS DE LA TAREA (es información para ti, no son variables de Python):"]
    for clave, valor in inputs.items():
        clave = mapa[clave]
        texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False, indent=2, default=str)
        if "\n" in texto:
            lineas.append(f"- {clave}:\n" + "\n".join("    " + l for l in texto.splitlines()))
        else:
            lineas.append(f"- {clave}: {texto}")
    return "\n".join(lineas)


def _interpret_text(
    cell_id: str, spec: LlmSpec, inputs: dict[str, Any], schema: dict[str, Any], campo_codigo: str,
    client: LLMClient, cache: LlmCache, cache_key: str,
) -> Interpretation:
    mapa = etiquetas(list(inputs))
    reglas = [_con_etiquetas(r, mapa) for r in spec.rules]
    system = (
        "Eres una célula de una red de células contextuales que escribe código.\n"
        "Tu única tarea es la indicada en INSTRUCCIONES, usando solo los DATOS recibidos.\n\n"
        f"INSTRUCCIONES:\n{_con_etiquetas(spec.instructions, mapa)}\n\n"
        + ("TU RESPUESTA SE VALIDARÁ CON ESTAS REGLAS:\n" + "\n".join(f"- {r}" for r in reglas) + "\n\n" if reglas else "")
        + _formato_texto(spec.output, campo_codigo)
    )
    errors: list[str] = []
    uso: dict[str, Any] = {}
    for attempt in range(1, spec.max_retries + 2):
        user = ficha_de_datos(inputs)
        if errors:
            user += "\n\nTu respuesta anterior no era válida:\n" + "\n".join(errors)
        try:
            raw = client.complete_text(system, user)
            uso = dict(getattr(client, "ultimo_uso", None) or {})
        except (LLMTransportError, TimeoutError, ConnectionError) as exc:
            errors = [f"$: fallo de comunicación con el LLM: {exc}"]
            continue
        value, errors = parse_text_response(raw, spec.output, campo_codigo)
        if not errors:
            errors = validate(value, schema)
        if not errors:
            cache.put(cache_key, value, {"cell": cell_id, "model": client.model, "inputs": inputs})
            return Interpretation(value, "llm", attempt, [], uso)
    return Interpretation(None, "error", spec.max_retries + 1, errors, uso)
