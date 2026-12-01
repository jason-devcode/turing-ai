import unittest
from pathlib import Path

from braincontext import Engine, SpecError, load_domain

from .helpers import make_domain

REPO = Path(__file__).resolve().parent.parent


class ConfigAuditDomainTest(unittest.TestCase):
    """Criterio de aceptación del PRD 0001: las dos reglas, sin LLM, idéntico en cada ejecución."""

    def test_report_includes_both_rules_and_is_stable(self):
        domain = load_domain(REPO / "domains" / "config_audit")
        expected = (
            "[router_reglas] Auditando config.py.\n"
            "[regla_retries] MAX_RETRIES = 5 (esperado == 3): NO cumple.\n"
            "[regla_timeout] TIMEOUT_SEC = 10 (esperado <= 15): cumple.\n"
            "[router_reglas] Reglas incumplidas: 1 de 2."
        )
        for _ in range(3):
            result = Engine(domain).run()
            self.assertEqual(result.report(), expected)
            self.assertEqual(result.errors, [])
            self.assertEqual(result.facts["regla_retries.ok"], False)
            self.assertEqual(result.facts["regla_timeout.ok"], True)

    def test_soporte_domain_validates(self):
        domain = load_domain(REPO / "domains" / "soporte_cliente")
        self.assertTrue(domain.uses_llm)
        self.assertIn("plazo_devolucion", domain.tools)


class EdgesTest(unittest.TestCase):
    def _domain(self, mode: str):
        return load_domain(make_domain(
            [
                {"id": "raiz", "edges": {"mode": mode, "to": [
                    {"when": "x > 1", "next": "a"},
                    {"when": "x > 2", "next": "b"},
                    {"next": "c"},
                ]}},
                {"id": "a", "conclusion": "a"},
                {"id": "b", "conclusion": "b"},
                {"id": "c", "conclusion": "c"},
            ],
            entry="raiz",
        ))

    def test_mode_all_fires_every_matching_edge_in_order(self):
        result = Engine(self._domain("all")).run({"x": 3})
        self.assertEqual(result.fired, ["raiz", "a", "b", "c"])

    def test_mode_first_fires_only_first_match(self):
        self.assertEqual(Engine(self._domain("first")).run({"x": 3}).fired, ["raiz", "a"])
        self.assertEqual(Engine(self._domain("first")).run({"x": 0}).fired, ["raiz", "c"])

    def test_missing_fact_in_condition_is_false(self):
        result = Engine(self._domain("first")).run({})
        self.assertEqual(result.fired, ["raiz", "c"])
        self.assertTrue(any(e["kind"] == "missing" for e in result.trace))

    def test_later_edges_see_facts_from_earlier_siblings(self):
        domain = load_domain(make_domain(
            [
                {"id": "raiz", "edges": [{"next": "a"}, {"when": "a.hecho", "next": "b"}], "summary": "fin {b.hecho}"},
                {"id": "a", "writes": {"a.hecho": "true"}},
                {"id": "b", "writes": {"b.hecho": "true"}},
            ],
            entry="raiz",
        ))
        result = Engine(domain).run()
        self.assertEqual(result.fired, ["raiz", "a", "b"])
        self.assertEqual(result.report(), "[raiz] fin true")

    def test_cell_fires_once_even_with_cycles(self):
        domain = load_domain(make_domain(
            [{"id": "a", "edges": ["b"]}, {"id": "b", "edges": ["a"]}],
            entry="a",
        ))
        result = Engine(domain).run()
        self.assertEqual(result.fired, ["a", "b"])
        self.assertTrue(any(e["kind"] == "skip" for e in result.trace))


class ChecksTest(unittest.TestCase):
    def test_heuristic_score_and_threshold(self):
        domain = load_domain(make_domain(
            [{
                "id": "n",
                "checks": [{"id": "activa", "threshold": 0.5, "score": [
                    {"when": "senal.a", "weight": 0.4},
                    {"when": "senal.b", "weight": 0.2},
                    {"when": "senal.c", "weight": 0.9},
                ]}],
            }],
            entry="n",
        ))
        r = Engine(domain).run({"senal.a": True, "senal.b": True, "senal.c": False})
        self.assertEqual(r.facts["n.activa.score"], 0.6)
        self.assertTrue(r.facts["n.activa"])
        r = Engine(domain).run({"senal.a": True, "senal.b": False, "senal.c": False})
        self.assertFalse(r.facts["n.activa"])

    def test_check_with_missing_fact_is_unknown(self):
        domain = load_domain(make_domain([{"id": "n", "checks": [{"id": "ok", "expr": "x == 1"}]}], entry="n"))
        self.assertIsNone(Engine(domain).run().facts["n.ok"])

    def test_custom_as_key(self):
        domain = load_domain(make_domain([{"id": "n", "checks": [{"id": "ok", "expr": "true", "as": "global.ok"}]}], entry="n"))
        self.assertTrue(Engine(domain).run().facts["global.ok"])


class SenseTest(unittest.TestCase):
    def test_builtin_and_domain_tools(self):
        domain = load_domain(make_domain(
            [{
                "id": "n",
                "sense": [
                    {"tool": "read_constant", "args": {"file_path": "cfg.py", "symbol": "LIMITE"}, "as": "cfg.limite"},
                    {"tool": "doble", "args": {"n": "{cfg.limite}"}, "as": "cfg.doble"},
                    {"tool": "read_constant", "args": {"file_path": "cfg.py", "symbol": "NO_EXISTE"}, "as": "cfg.nada"},
                ],
            }],
            entry="n",
            files={"cfg.py": "LIMITE = 21\n"},
            tools_py="def register(r):\n    r.register('doble', lambda ctx, n: n * 2)\n",
        ))
        result = Engine(domain).run()
        self.assertEqual(result.facts["cfg.limite"], 21)
        self.assertEqual(result.facts["cfg.doble"], 42)
        self.assertIsNone(result.facts["cfg.nada"])
        self.assertEqual(len(result.errors), 1)

    def test_paths_outside_project_are_rejected(self):
        domain = load_domain(make_domain(
            [{"id": "n", "sense": [{"tool": "file_exists", "args": {"file_path": "../domain.json"}, "as": "f"}]}],
            entry="n",
        ))
        result = Engine(domain).run()
        self.assertIsNone(result.facts["f"])
        self.assertIn("fuera del proyecto", result.errors[0])


class ValidationTest(unittest.TestCase):
    def test_collects_all_errors(self):
        root = make_domain(
            [
                {"id": "a", "edges": ["fantasma"], "checks": [{"id": "x", "expr": "1 +"}], "rara": 1},
                {"id": "b", "sense": [{"tool": "no_registrada", "as": "k"}], "conclusion": "{abc"},
            ],
            entry="nadie",
        )
        with self.assertRaises(SpecError) as ctx:
            load_domain(root)
        text = "\n".join(ctx.exception.errors)
        for fragment in ["claves desconocidas", "sintaxis inválida", "'fantasma'", "no_registrada", "llave sin cerrar", "'entry'"]:
            self.assertIn(fragment, text)


if __name__ == "__main__":
    unittest.main()
