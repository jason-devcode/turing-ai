import unittest

from braincontext.expr import (
    ExprError,
    MissingFact,
    compile_expr,
    evaluate,
    referenced_facts,
    render_template,
    render_value,
)

FACTS = {"config.MAX_RETRIES": 5, "regla.ok": False, "ticket.texto": "pata rota", "lista": [1, 2, 3]}


class EvaluateTest(unittest.TestCase):
    def test_dotted_names_are_fact_keys(self):
        self.assertTrue(evaluate("config.MAX_RETRIES == 5", FACTS))
        self.assertFalse(evaluate("regla.ok", FACTS))

    def test_json_literals(self):
        self.assertTrue(evaluate("regla.ok == false", FACTS))
        self.assertIsNone(evaluate("null", FACTS))

    def test_operators(self):
        self.assertTrue(evaluate("1 < config.MAX_RETRIES <= 5", FACTS))
        self.assertTrue(evaluate("'rota' in ticket.texto and not regla.ok", FACTS))
        self.assertEqual(evaluate("'a' if regla.ok else 'b'", FACTS), "b")
        self.assertEqual(evaluate("lista[0] + len(lista) * 2", FACTS), 7)
        self.assertEqual(evaluate("sum([true, false, true])", FACTS), 2)

    def test_fact_functions(self):
        self.assertTrue(evaluate("has('regla.ok')", FACTS))
        self.assertFalse(evaluate("has('no.existe')", FACTS))
        self.assertEqual(evaluate("get('no.existe', 7)", FACTS), 7)

    def test_missing_fact(self):
        with self.assertRaises(MissingFact) as ctx:
            evaluate("no.existe == 1", FACTS)
        self.assertEqual(ctx.exception.key, "no.existe")

    def test_rejects_unsafe_constructs(self):
        for src in [
            "__import__('os')",
            "'x'.upper()",
            "(lambda: 1)()",
            "[x for x in lista]",
            "2 ** 999999",
            "lista[0:2]",
            "open('f')",
        ]:
            with self.subTest(src=src), self.assertRaises(ExprError):
                compile_expr(src)

    def test_type_errors_become_expr_errors(self):
        with self.assertRaises(ExprError):
            evaluate("null < 3", FACTS)

    def test_referenced_facts(self):
        self.assertEqual(
            referenced_facts("config.MAX_RETRIES == 3 and has('x.y') and len(lista) > true"),
            ["config.MAX_RETRIES", "x.y", "lista"],
        )


class TemplateTest(unittest.TestCase):
    def test_render(self):
        text, missing = render_template("Valor {config.MAX_RETRIES}: {'ok' if regla.ok else 'mal'} {{literal}}", FACTS)
        self.assertEqual(text, "Valor 5: mal {literal}")
        self.assertEqual(missing, [])

    def test_render_missing_shows_question_mark(self):
        text, missing = render_template("x={no.existe}", FACTS)
        self.assertEqual(text, "x=?")
        self.assertEqual(missing, ["no.existe"])

    def test_render_formats_json_values(self):
        text, _ = render_template("{regla.ok} {null} {lista}", FACTS)
        self.assertEqual(text, "false null [1, 2, 3]")

    def test_render_value_keeps_types(self):
        self.assertEqual(render_value("{config.MAX_RETRIES}", FACTS), 5)
        self.assertEqual(render_value({"a": ["n={config.MAX_RETRIES}"]}, FACTS), {"a": ["n=5"]})

    def test_unbalanced_braces(self):
        with self.assertRaises(ExprError):
            render_template("abc {regla.ok", FACTS)
        with self.assertRaises(ExprError):
            render_template("abc }", FACTS)


if __name__ == "__main__":
    unittest.main()
