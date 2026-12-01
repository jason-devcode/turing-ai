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
