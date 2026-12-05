import json
import tempfile
import unittest
from pathlib import Path

from braincontext import Engine, LlmCache, load_domain
from braincontext.llm import build_schema, validate

from .helpers import make_domain


class FakeClient:
    """Cliente LLM falso: devuelve las respuestas en orden y cuenta las llamadas."""

    model = "fake"

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def complete_json(self, system, user, schema):
        self.calls.append(user)
        return self.responses.pop(0)


CELL = {
    "id": "clasifica",
    "llm": {
        "instructions": "Clasifica",
        "inputs": ["texto"],
        "output": {"intencion": {"type": "string", "enum": ["a", "b"]}, "urgente": {"type": "boolean"}},
    },
    "edges": {"mode": "first", "to": [{"when": "clasifica.intencion == 'a'", "next": "rama_a"}, {"next": "rama_b"}]},
}
LEAVES = [{"id": "rama_a", "conclusion": "A"}, {"id": "rama_b", "conclusion": "B"}]


class ValidateTest(unittest.TestCase):
    def test_schema_validation(self):
        schema = build_schema({"n": {"type": "integer", "minimum": 0}, "e": {"enum": ["x"]}})
        self.assertEqual(validate({"n": 1, "e": "x"}, schema), [])
        errors = validate({"n": -1, "e": "y", "extra": 1}, schema)
        self.assertEqual(len(errors), 3)
        self.assertTrue(validate({"n": True, "e": "x"}, schema))  # bool no es integer
        self.assertTrue(validate({"e": "x"}, schema))  # falta n


class LlmCellTest(unittest.TestCase):
    def setUp(self):
        self.domain = load_domain(make_domain([CELL, *LEAVES], entry="clasifica", facts={"texto": "hola"}))
        self.cache_path = Path(tempfile.mkdtemp()) / "llm.json"

    def test_llm_output_drives_deterministic_routing(self):
        client = FakeClient(json.dumps({"intencion": "a", "urgente": True}))
        result = Engine(self.domain, llm=client).run()
        self.assertEqual(result.fired, ["clasifica", "rama_a"])
        self.assertEqual(result.facts["clasifica.urgente"], True)

    def test_invalid_answer_is_retried_with_errors(self):
        client = FakeClient("no json", json.dumps({"intencion": "zzz", "urgente": True}), json.dumps({"intencion": "b", "urgente": False}))
        result = Engine(self.domain, llm=client).run()
        self.assertEqual(len(client.calls), 3)
        self.assertIn("no está en", client.calls[2])
        self.assertEqual(result.fired, ["clasifica", "rama_b"])

    def test_transport_errors_count_as_failed_attempts(self):
        class Flaky(FakeClient):
            def complete_json(self, system, user, schema):
                self.calls.append(user)
                if len(self.calls) == 1:
                    raise TimeoutError("timed out")
                return self.responses.pop(0)

        client = Flaky(json.dumps({"intencion": "a", "urgente": False}))
        result = Engine(self.domain, llm=client).run()
        self.assertEqual(len(client.calls), 2)
        self.assertIn("fallo de comunicación", client.calls[1])
        self.assertEqual(result.fired, ["clasifica", "rama_a"])

    def test_exhausted_retries_leave_null_facts(self):
        client = FakeClient("x", "x", "x")
        result = Engine(self.domain, llm=client).run()
        self.assertIsNone(result.facts["clasifica.intencion"])
        self.assertIn("clasifica.llm_error", result.facts)
        self.assertEqual(result.fired, ["clasifica", "rama_b"])
        self.assertTrue(result.errors)

    def test_cache_makes_reruns_identical_without_calling_llm(self):
        first = FakeClient(json.dumps({"intencion": "a", "urgente": False}))
        r1 = Engine(self.domain, llm=first, cache=LlmCache(self.cache_path)).run()
        second = FakeClient()  # sin respuestas: fallaría si se le llamara
        r2 = Engine(self.domain, llm=second, cache=LlmCache(self.cache_path)).run()
        self.assertEqual(second.calls, [])
        self.assertEqual(r1.report(), r2.report())
        self.assertEqual(r1.facts, r2.facts)

    def test_cache_key_depends_on_inputs(self):
        Engine(self.domain, llm=FakeClient(json.dumps({"intencion": "a", "urgente": False})), cache=LlmCache(self.cache_path)).run()
        client = FakeClient(json.dumps({"intencion": "b", "urgente": False}))
        result = Engine(self.domain, llm=client, cache=LlmCache(self.cache_path)).run({"texto": "otro"})
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(result.fired, ["clasifica", "rama_b"])

    def test_without_client_is_an_explicit_error(self):
        result = Engine(self.domain).run()
        self.assertIsNone(result.facts["clasifica.intencion"])
        self.assertIn("requiere LLM", result.errors[0])


if __name__ == "__main__":
    unittest.main()


class OllamaBodyTest(unittest.TestCase):
    def test_request_disables_thinking_by_default(self):
        from unittest import mock
        from braincontext.llm import OllamaClient

        sent = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"message": {"content": "{}"}}).encode()

        def fake_urlopen(req, timeout=None):
            sent.update(json.loads(req.data))
            return Resp()

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            OllamaClient(model="qwen3:4b").complete_json("s", "u", {"type": "object"})
        self.assertIs(sent["think"], False)


class CodigoComoTextoTest(unittest.TestCase):
    """ADR 0031: el código viaja como texto (bloque ```), no dentro de JSON."""

    OUTPUT = {
        "objetivo": {"enum": ["implementacion", "test"]},
        "explicacion": {"type": "string"},
        "codigo": {"type": "code", "language": "python"},
    }

    def test_metadata_lines_and_code_block_are_separated(self):
        from braincontext.llm import parse_text_response

        raw = "objetivo: test\n**explicacion**: el test esperaba otro valor\n\n```python\nimport os\n\ndef f(x):\n    return '[\\n]'\n```\nfin"
        value, errors = parse_text_response(raw, self.OUTPUT, "codigo")
        self.assertEqual(errors, [])
        self.assertEqual(value["objetivo"], "test")
        self.assertEqual(value["explicacion"], "el test esperaba otro valor")
        self.assertEqual(value["codigo"], "import os\n\ndef f(x):\n    return '[\\n]'\n")  # sin doble escape

    def test_missing_block_is_an_error_and_is_retried(self):
        from braincontext.llm import LlmCache, interpret
        from braincontext.spec import LlmSpec

        class Texto:
            model = "fake"

            def __init__(self):
                self.respuestas = ["objetivo: test\nsin bloque", "objetivo: implementacion\nexplicacion: x\n```python\ndef f():\n    return 1\n```"]
                self.users = []

            def complete_text(self, system, user):
                self.users.append(user)
                return self.respuestas.pop(0)

        spec = LlmSpec("Corrige.", [], self.OUTPUT, 2, [], None)
        client = Texto()
        r = interpret("reparar", spec, {}, client, LlmCache(None))
        self.assertEqual(r.output["objetivo"], "implementacion")
        self.assertEqual(r.attempts, 2)
        self.assertIn("falta el bloque de código", client.users[1])

    def test_spec_allows_one_code_field(self):
        cell = {"id": "c", "llm": {"instructions": "x", "inputs": [], "output": {
            "a": {"type": "code"}, "b": {"type": "code"}}}}
        with self.assertRaises(Exception) as ctx:
            load_domain(make_domain([cell], "c"))
        self.assertIn("como máximo un campo de tipo 'code'", str(ctx.exception))


class FichaDeDatosTest(unittest.TestCase):
    def test_inputs_are_a_sheet_without_a_datos_root(self):
        from braincontext.llm import ficha_de_datos

        ficha = ficha_de_datos({"fn.nombre": "guardar", "fn.ejemplos": ["a -> b"], "fn.descripcion": "línea 1\nlínea 2"})
        self.assertNotIn('"datos"', ficha)
        self.assertIn("- nombre: guardar", ficha)  # etiqueta, no la clave interna fn.nombre
        self.assertNotIn("fn.", ficha)
        self.assertIn("- descripcion:\n    línea 1\n    línea 2", ficha)
        self.assertIn("no son variables de Python", ficha)


class EtiquetasTest(unittest.TestCase):
    def test_internal_keys_become_natural_labels(self):
        from braincontext.llm import _con_etiquetas, etiquetas

        mapa = etiquetas(["fn.nombre", "fn.ejemplos", "escribir_test.resultado.error", "cambio.error"])
        self.assertEqual(mapa["fn.nombre"], "nombre")
        self.assertEqual(mapa["escribir_test.resultado.error"], "resultado_error")  # 'error' se repite
        self.assertEqual(mapa["cambio.error"], "cambio_error")
        texto = _con_etiquetas("Llama a fn.nombre; usa fn.ejemplos y os.path.join.", mapa)
        self.assertEqual(texto, "Llama a nombre; usa ejemplos y os.path.join.")


class EnumDesdeFactTest(unittest.TestCase):
    def test_enum_from_is_filled_with_a_fact(self):
        from braincontext.llm import build_schema, resolver_enums

        output = {"pasos": {"type": "array", "items": {"type": "object", "properties": {"funcion": {"enum_from": "plan.nombres"}}}}}
        schema = build_schema(resolver_enums(output, {"plan.nombres": ["alta", "valor"]}))
        funcion = schema["properties"]["pasos"]["items"]["properties"]["funcion"]
        self.assertEqual(funcion["enum"], ["alta", "valor"])
        self.assertNotIn("enum_from", funcion)


class ExploracionTest(unittest.TestCase):
    """ADR 0038: los reintentos exploran (otra temperatura y semilla) y se pueden pedir varios candidatos."""

    def _cliente(self):
        from dataclasses import dataclass, field

        @dataclass
        class Registro:
            model: str = "fake"
            temperature: float = 0.0
            seed: int = 42
            vistos: list = field(default_factory=list)

            def complete_json(self, system, user, schema):
                Registro.todos.append((self.temperature, self.seed))
                return json.dumps({"x": "a"})

        Registro.todos = []
        return Registro

    def test_variant_changes_temperature_and_seed(self):
        from braincontext.llm import LlmCache, interpret
        from braincontext.spec import LlmSpec

        Cliente = self._cliente()
        spec = LlmSpec("Responde.", [], {"x": {"type": "string"}}, 0, [], None, 0.5)
        interpret("c", spec, {}, Cliente(), LlmCache(None), variante=0)
        interpret("c", spec, {}, Cliente(), LlmCache(None), variante=2)
        self.assertEqual(Cliente.todos, [(0.0, 42), (0.5, 44)])

    def test_engine_asks_for_several_candidates_and_explores_on_retry(self):
        Cliente = self._cliente()
        cell = {"id": "c", "llm": {"instructions": "x", "inputs": [], "output": {"x": {"type": "string"}}, "explorar": 0.5, "candidatos": 2}}
        res = Engine(load_domain(make_domain([cell], "c")), llm=Cliente()).run()
        self.assertEqual(len(res.facts["c.candidatos"]), 2)
        self.assertEqual(Cliente.todos, [(0.0, 42), (0.5, 43)])


class MetadatosNormalizadosTest(unittest.TestCase):
    def test_field_names_and_enum_values_ignore_case_and_accents(self):
        from braincontext.llm import parse_text_response

        output = {"objetivo": {"enum": ["implementacion", "test"]}, "codigo": {"type": "code"}}
        valor, errores = parse_text_response("**Objetivo**: Implementación\n```python\nx = 1\n```", output, "codigo")
        self.assertEqual(errores, [])
        self.assertEqual(valor["objetivo"], "implementacion")


class CamposOpcionalesTest(unittest.TestCase):
    def test_optional_metadata_may_be_missing(self):
        """Peldaño 8 (r2): el modelo devolvió solo las ediciones, sin 'objetivo:' ni 'explicacion:'."""
        from braincontext.llm import LlmCache, interpret
        from braincontext.spec import LlmSpec

        class Texto:
            model = "fake"

            def complete_text(self, system, user):
                return "```python\n<<<<<<< BUSCAR\nx = 1\n=======\nx = 2\n>>>>>>> REEMPLAZAR\n```"

        output = {"objetivo": {"enum": ["implementacion", "test"], "opcional": True}, "explicacion": {"type": "string", "opcional": True},
                  "codigo": {"type": "code", "language": "python"}}
        r = interpret("reparar", LlmSpec("Corrige.", [], output, 0, [], None), {}, Texto(), LlmCache(None))
        self.assertIsNotNone(r.output, r.errors)
        self.assertIn("BUSCAR", r.output["codigo"])
