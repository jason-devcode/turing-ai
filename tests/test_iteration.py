import json
import unittest

from braincontext import Engine, SpecError, load_domain

from .helpers import make_domain


class LoopTest(unittest.TestCase):
    def test_loop_until_condition(self):
        domain = load_domain(make_domain(
            [
                {"id": "raiz", "writes": {"n": "0"}, "loop": {"body": "inc", "until": "n >= 3", "max_iter": 10}, "conclusion": "n={n}"},
                {"id": "inc", "writes": {"n": "n + 1"}},
            ],
            entry="raiz",
        ))
        result = Engine(domain).run()
        self.assertEqual(result.facts["n"], 3)
        self.assertEqual(result.facts["raiz.loop"], {"iteraciones": 3, "terminado": True, "atasco": False, "agotado": False})
        self.assertEqual(result.facts["raiz.loop.terminado"], True)  # aplanado
        self.assertEqual(result.fired.count("inc"), 3)  # se dispara una vez por ámbito
        self.assertEqual(result.report(), "[raiz] n=3")

    def test_loop_max_iter(self):
        domain = load_domain(make_domain(
            [{"id": "raiz", "writes": {"n": "0"}, "loop": {"body": "inc", "until": "false", "max_iter": 4}}, {"id": "inc", "writes": {"n": "n + 1"}}],
            entry="raiz",
        ))
        result = Engine(domain).run()
        self.assertEqual(result.facts["n"], 4)
        self.assertTrue(result.facts["raiz.loop.agotado"])

    def test_stuck_detection(self):
        domain = load_domain(make_domain(
            [
                {"id": "raiz", "writes": {"n": "0"}, "loop": {"body": "inc", "until": "false", "max_iter": 10, "progress": "min(n, 2)", "patience": 2}},
                {"id": "inc", "writes": {"n": "n + 1"}},
            ],
            entry="raiz",
        ))
        result = Engine(domain).run()
        # progreso: 1, 2, 2, 2 -> sin cambios dos vueltas seguidas -> atasco en la 4ª
        self.assertEqual(result.facts["raiz.loop"], {"iteraciones": 4, "terminado": False, "atasco": True, "agotado": False})
        self.assertTrue(any(e["kind"] == "stuck" for e in result.trace))

    def test_body_subnetwork_refires_each_iteration(self):
        domain = load_domain(make_domain(
            [
                {"id": "raiz", "writes": {"visitas": "[]"}, "loop": {"body": "a", "until": "len(visitas) >= 4", "max_iter": 5}},
                {"id": "a", "writes": {"visitas": "visitas + ['a']"}, "edges": ["b"]},
                {"id": "b", "writes": {"visitas": "visitas + ['b']"}},
            ],
            entry="raiz",
        ))
        self.assertEqual(Engine(domain).run().facts["visitas"], ["a", "b", "a", "b"])

    def test_body_cannot_reenter_running_ancestor(self):
        domain = load_domain(make_domain(
            [{"id": "raiz", "loop": {"body": "a", "until": "false", "max_iter": 2}}, {"id": "a", "edges": ["raiz"]}],
            entry="raiz",
        ))
        result = Engine(domain).run()
        self.assertEqual(result.fired, ["raiz", "a", "a"])
        self.assertTrue(any(e["kind"] == "skip" and "ciclo" in e["reason"] for e in result.trace))


class ForeachTest(unittest.TestCase):
    def test_foreach_flattens_items(self):
        domain = load_domain(make_domain(
            [
                {"id": "raiz", "writes": {"total": "0", "nombres": "[]"}, "foreach": {"in": "items", "as": "it", "body": "sumar"}, "conclusion": "{total} {nombres}"},
                {"id": "sumar", "writes": {"total": "total + it.precio * it.cantidad", "nombres": "nombres + [str(it.index) + ':' + it.nombre]"}},
            ],
            entry="raiz",
            facts={"items": [{"nombre": "a", "precio": 2, "cantidad": 3}, {"nombre": "b", "precio": 1, "cantidad": 4}]},
        ))
        result = Engine(domain).run()
        self.assertEqual(result.facts["total"], 10)
        self.assertEqual(result.facts["nombres"], ["0:a", "1:b"])
        self.assertEqual(result.facts["raiz.foreach.total"], 2)

    def test_stale_flattened_keys_are_removed(self):
        domain = load_domain(make_domain(
            [
                {"id": "raiz", "writes": {"vistos": "[]"}, "foreach": {"in": "items", "as": "it", "body": "ver"}},
                {"id": "ver", "writes": {"vistos": "vistos + [has('it.extra')]"}},
            ],
            entry="raiz",
            facts={"items": [{"extra": 1}, {"otro": 2}]},
        ))
        self.assertEqual(Engine(domain).run().facts["vistos"], [True, False])

    def test_non_list_is_an_error(self):
        domain = load_domain(make_domain(
            [{"id": "raiz", "foreach": {"in": "x", "as": "i", "body": "b"}}, {"id": "b"}], entry="raiz", facts={"x": 3},
        ))
        result = Engine(domain).run()
        self.assertIn("lista", result.errors[0])
        self.assertEqual(result.fired, ["raiz"])


class ActAndPermissionsTest(unittest.TestCase):
    TOOLS = (
        "def register(r):\n"
        "    r.register('escribir', lambda ctx, texto: (ctx.safe_path('salida.txt').write_text(texto), {'ok': True})[1], effect='write')\n"
    )

    def test_effectful_tool_requires_permission(self):
        root = make_domain(
            [{"id": "n", "act": [{"tool": "escribir", "args": {"texto": "hola"}, "as": "r"}]}],
            entry="n",
            tools_py=self.TOOLS,
        )
        with self.assertRaises(SpecError) as ctx:
            load_domain(root)
        self.assertIn("requiere el permiso 'write'", "\n".join(ctx.exception.errors))

    def test_act_runs_after_decisions_and_respects_when(self):
        root = make_domain(
            [{
                "id": "n",
                "checks": [{"id": "escribir", "expr": "modo == 'real'"}],
                "act": [{"tool": "escribir", "args": {"texto": "hola"}, "as": "r", "when": "n.escribir"}],
            }],
            entry="n",
            tools_py=self.TOOLS,
        )
        meta = json.loads((root / "domain.json").read_text())
        meta["permissions"] = {"write": True}
        (root / "domain.json").write_text(json.dumps(meta))
        domain = load_domain(root)
        Engine(domain).run({"modo": "simulado"})
        self.assertFalse((domain.project_root / "salida.txt").exists())
        Engine(domain).run({"modo": "real"})
        self.assertEqual((domain.project_root / "salida.txt").read_text(), "hola")

    def test_invalid_permissions_and_bodies(self):
        root = make_domain(
            [{"id": "a", "loop": {"body": "nadie", "until": "true"}, "foreach": {"in": "x", "as": "i", "body": "a"}}],
            entry="a",
        )
        meta = json.loads((root / "domain.json").read_text())
        meta["permissions"] = {"root": True}
        (root / "domain.json").write_text(json.dumps(meta))
        with self.assertRaises(SpecError) as ctx:
            load_domain(root)
        text = "\n".join(ctx.exception.errors)
        self.assertIn("'permissions'", text)
        self.assertIn("loop.body apunta a una célula inexistente", text)
        self.assertIn("foreach.body no puede ser la propia célula", text)


class LlmInputsTest(unittest.TestCase):
    def test_prefix_inputs_and_rules(self):
        from braincontext.llm import collect_inputs

        facts = {"fn": {"a": 1, "b": 2}, "fn.a": 1, "fn.b": 2, "x.y": 3, "x.z": 4, "x.o": {"k": 1}, "x.o.k": 1}
        self.assertEqual(collect_inputs(["fn.*"], facts), {"fn": {"a": 1, "b": 2}})
        self.assertEqual(collect_inputs(["x.*", "nada"], facts), {"x.o.k": 1, "x.y": 3, "x.z": 4, "nada": None})


if __name__ == "__main__":
    unittest.main()
