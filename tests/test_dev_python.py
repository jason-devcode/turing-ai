"""Flujo completo de dev_python con un LLM simulado (sin Ollama)."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from braincontext import Engine, load_domain

REPO = Path(__file__).resolve().parent.parent

PLAN = {
    "paquete": "calculos",
    "descripcion": "Operaciones de ejemplo",
    "modulos": [{
        "nombre": "aritmetica",
        "proposito": "operaciones",
        "funciones": [
            {"nombre": "doble", "firma": "doble(x: int) -> int", "descripcion": "Devuelve 2*x.", "devuelve": "el doble de x, en unidades", "ejemplos": ["doble(2) -> 4"]},
            {"nombre": "sumar", "firma": "def sumar(a: int, b: int) -> int:", "descripcion": "Suma a y b.", "devuelve": "la suma de a y b, en unidades", "ejemplos": ["sumar(1, 2) -> 3"]},
        ],
    }],
    "reglas_negocio": [{"id": "minimo_positivo", "descripcion": "El valor debe ser positivo."}],
}


class FakeDevLLM:
    """Responde según la célula (reconocida por sus instrucciones). Opcionalmente se equivoca a propósito."""

    model = "fake"

    def __init__(self, plan_errors_first=False, buggy_impl=False, bad_rule_first=False, ineffective_first_fix=False, buggy_both=False):
        self.plan_errors_first = plan_errors_first
        self.buggy_impl = buggy_impl or ineffective_first_fix
        self.buggy_both = buggy_both
        self.bad_rule_first = bad_rule_first
        self.ineffective_first_fix = ineffective_first_fix
        self.calls: list[str] = []
        self.repair_inputs: list[dict] = []

    def complete_json(self, system, user, schema):
        datos = json.loads(user.split("\n\nTu respuesta anterior")[0])["datos"]
        if "arquitecto" in system:
            self.calls.append("plan")
            if self.plan_errors_first and not datos.get("plan.errores"):
                return json.dumps({**PLAN, "paquete": "json"})  # choca con la biblioteca estándar
            return json.dumps(PLAN)
        if "tests unittest de UNA función" in system:
            self.calls.append("test")
            nombre = datos["fn.nombre"]
            casos = {"doble": "self.assertEqual(doble(2), 4)", "sumar": "self.assertEqual(sumar(1, 2), 3)"}
            return json.dumps({"codigo": f"def test_{nombre}(self):\n    {casos[nombre]}\n"})
        if "Implementa UNA función" in system:
            self.calls.append("impl")
            nombre = re.search(r"def (\w+)", datos["implementar.ctx.stub"]).group(1)
            cuerpo = {
                "doble": "return x * 3" if (self.buggy_impl or self.buggy_both) else "return x * 2",
                "sumar": "return a - b" if self.buggy_both else "return a + b",
            }[nombre]
            firma = re.search(r"(def .*?):\n", datos["implementar.ctx.stub"]).group(1)
            return json.dumps({"codigo": f"{firma}:\n    {cuerpo}\n", "imports": []})
        if "Un test falla" in system:
            self.calls.append("reparar")
            self.repair_inputs.append(datos)
            if "sumar" in (datos.get("reparar.ctx.impl_codigo") or ""):
                codigo = "def sumar(a: int, b: int) -> int:\n    return a + b\n"
            elif self.ineffective_first_fix and not datos.get("correccion.descartados"):
                codigo = "def doble(x: int) -> int:\n    return x * 4\n"  # sigue mal: debe detectarse como sin efecto
            else:
                codigo = "def doble(x: int) -> int:\n    return x * 2\n"
            return json.dumps({"objetivo": "implementacion", "explicacion": "corrige la operación", "codigo": codigo, "imports": []})
        if "Convierte UNA regla" in system:
            self.calls.append("regla")
            if self.bad_rule_first and not datos.get("celula_regla.resultado.error"):
                return json.dumps({"hechos": [{"clave": "valor.actual", "tipo": "number", "ejemplo": 5}], "condicion": "otro.dato > 0", "si_cumple": "ok", "si_incumple": "no"})
            return json.dumps({
                "hechos": [{"clave": "valor.actual", "tipo": "number", "ejemplo": 5}],
                "condicion": "valor.actual > 0",
                "si_cumple": "El valor es positivo.",
                "si_incumple": "El valor no es positivo.",
            })
        raise AssertionError(f"célula no reconocida: {system[:200]}")


class DevPythonFlowTest(unittest.TestCase):
    def run_flow(self, llm):
        project = Path(tempfile.mkdtemp(prefix="bc_dev_")) / "proyecto"
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        result = Engine(domain, llm=llm).run({"contexto.texto": "Un sistema de cálculos sencillos con reglas de negocio."})
        return project, result

    def test_happy_path_builds_project_tests_and_business_network(self):
        llm = FakeDevLLM()
        project, result = self.run_flow(llm)
        self.assertEqual(result.errors, [])
        self.assertTrue(result.facts["pruebas.ok"])
        self.assertEqual(result.facts["pruebas.total"], 2)
        code = (project / "calculos/aritmetica.py").read_text()
        self.assertIn("return x * 2", code)
        self.assertNotIn("NotImplementedError", code)
        self.assertIn("def test_doble(self):", (project / "tests/test_aritmetica.py").read_text())
        self.assertTrue((project / "CONTEXTO.md").is_file())
        # Red de negocio generada, válida y ejecutable por sí misma
        self.assertTrue(result.facts["red.ok"])
        generated = Engine(load_domain(project / "brain")).run()
        self.assertEqual(generated.errors, [])
        self.assertIn("1 de 1 reglas se cumplen", generated.report())
        self.assertEqual(llm.calls, ["plan", "test", "test", "impl", "impl", "regla"])
        self.assertIn("Tests: 2/2 pasan", result.conclusions[-1].text)

    def test_plan_errors_are_fed_back(self):
        llm = FakeDevLLM(plan_errors_first=True)
        _, result = self.run_flow(llm)
        self.assertEqual(llm.calls[:2], ["plan", "plan"])
        self.assertEqual(result.facts["fase_plan.loop.iteraciones"], 2)
        self.assertTrue(result.facts["plan.ok"])

    def test_failing_test_is_repaired_in_correction_loop(self):
        llm = FakeDevLLM(buggy_impl=True)
        project, result = self.run_flow(llm)
        self.assertIn("reparar", llm.calls)
        self.assertTrue(result.facts["pruebas.ok"])
        self.assertTrue(result.facts["cambio.ok"])
        self.assertIn("return x * 2", (project / "calculos/aritmetica.py").read_text())

    def test_repair_receives_exact_failing_line_and_rules(self):
        llm = FakeDevLLM(buggy_impl=True)
        self.run_flow(llm)
        datos = llm.repair_inputs[0]
        self.assertEqual(datos["reparar.ctx.linea_que_falla"], "self.assertEqual(doble(2), 4)")
        self.assertEqual(datos["plan.reglas"], [{"id": "minimo_positivo", "descripcion": "El valor debe ser positivo."}])

    def test_ineffective_fix_is_fed_back(self):
        llm = FakeDevLLM(ineffective_first_fix=True)
        _, result = self.run_flow(llm)
        self.assertEqual(llm.calls.count("reparar"), 2)
        self.assertIn("no arregló tests.test_aritmetica.TestAritmetica.test_doble", llm.repair_inputs[1]["correccion.descartados"][0])
        self.assertTrue(result.facts["pruebas.ok"])

    def test_failures_are_rotated(self):
        llm = FakeDevLLM(buggy_both=True)
        _, result = self.run_flow(llm)
        reparadas = {re.search(r"def (\w+)", d["reparar.ctx.impl_codigo"]).group(1) for d in llm.repair_inputs}
        self.assertEqual(reparadas, {"doble", "sumar"})
        self.assertTrue(result.facts["pruebas.ok"])

    def test_invalid_rule_cell_is_retried_with_error(self):
        llm = FakeDevLLM(bad_rule_first=True)
        _, result = self.run_flow(llm)
        self.assertEqual(llm.calls.count("regla"), 2)
        self.assertTrue(result.facts["red.ok"])

    def test_without_context_nothing_is_built(self):
        project = Path(tempfile.mkdtemp(prefix="bc_dev_")) / "proyecto"
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        result = Engine(domain, llm=FakeDevLLM()).run()
        self.assertFalse(project.exists() and any(project.iterdir()))
        self.assertIn("Falta el contexto", result.report())

    def test_existing_project_is_not_overwritten(self):
        llm = FakeDevLLM()
        project, _ = self.run_flow(llm)
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        result = Engine(domain, llm=FakeDevLLM()).run({"contexto.texto": "Un sistema de cálculos sencillos con reglas de negocio."})
        self.assertFalse(result.facts["estructura.ok"])
        self.assertIn("ya existe", result.facts["estructura.error"])


if __name__ == "__main__":
    unittest.main()


class RolesAndNormalizationTest(unittest.TestCase):
    def test_roles_route_calls_to_different_models(self):
        class Named(FakeDevLLM):
            def __init__(self, model):
                super().__init__()
                self.model = model

        lenguaje, codigo = Named("general"), Named("coder")
        project = Path(tempfile.mkdtemp(prefix="bc_dev_")) / "proyecto"
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        result = Engine(domain, llm=codigo, llms={"lenguaje": lenguaje, "codigo": codigo}).run(
            {"contexto.texto": "Un sistema de cálculos sencillos con reglas de negocio."}
        )
        self.assertTrue(result.facts["pruebas.ok"])
        self.assertEqual(lenguaje.calls, ["plan", "regla"])
        self.assertEqual(codigo.calls, ["test", "test", "impl", "impl"])
        models = {e["cell"]: e["model"] for e in result.trace if e["kind"] == "llm"}
        self.assertEqual(models["planificar"], "general")
        self.assertEqual(models["implementar"], "coder")

    def test_unknown_role_is_a_validation_error(self):
        from braincontext import SpecError

        from .helpers import make_domain

        root = make_domain(
            [{"id": "n", "llm": {"instructions": "x", "inputs": [], "output": {"a": {"type": "string"}}, "role": "inexistente"}}],
            entry="n",
        )
        with self.assertRaises(SpecError) as ctx:
            load_domain(root)
        self.assertIn("llm.role 'inexistente'", "\n".join(ctx.exception.errors))

    def test_plan_identifiers_are_normalized(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("dev_tools", REPO / "domains" / "dev_python" / "tools.py")
        tools = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tools)
        self.assertEqual(tools.normalize_ident("línea_supera_100_unidades"), "linea_supera_100_unidades")
        self.assertEqual(tools.normalize_ident("Cálculo Total"), "calculo_total")
        self.assertEqual(tools.normalize_ident("calcularIVA"), "calcular_iva")
        self.assertEqual(tools.normalize_ident("2fases"), "_2fases")

        plan = tools.validar_plan(
            None,
            paquete="Tienda Online",
            modulos=[{"nombre": "Cálculos", "funciones": [
                {"nombre": "aplicarIVA", "firma": "aplicarIVA(precio: float) -> float", "descripcion": "", "devuelve": "precio con IVA en euros", "ejemplos": []},
            ]}],
            reglas=[{"id": "línea_máxima", "descripcion": "x"}],
        )
        self.assertTrue(plan["ok"], plan["errores"])
        self.assertEqual(plan["paquete"], "tienda_online")
        fn = plan["funciones"][0]
        self.assertEqual((fn["nombre"], fn["firma"], fn["archivo"]), ("aplicar_iva", "aplicar_iva(precio: float) -> float", "tienda_online/calculos.py"))
        self.assertEqual(plan["reglas"][0]["id"], "linea_maxima")
        self.assertEqual(len(plan["normalizaciones"]), 5)

        bad = tools.validar_plan(None, paquete="json", modulos=[{"nombre": "class", "funciones": [{"nombre": "f", "firma": "f(", "descripcion": ""}]}])
        self.assertFalse(bad["ok"])
        text = "\n".join(bad["errores"])
        self.assertIn("usa por ejemplo 'json_app'", text)
        self.assertIn("palabra reservada", text)


class InsertarTestNormalizationTest(unittest.TestCase):
    def test_prompt_paths_imports_and_wrapping_class_are_normalized(self):
        import importlib.util

        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        spec = importlib.util.spec_from_file_location("dev_tools2", REPO / "domains" / "dev_python" / "tools.py")
        tools = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tools)
        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_ins_")))
        write_file(ctx, "tests/test_m.py", "import unittest\n\nfrom pkg.m import doble\n\n\nclass TestM(unittest.TestCase):\n    pass\n")
        codigo = (
            "import unittest\nfrom pkg.m import doble\n\n"
            "class TestDoble(unittest.TestCase):\n"
            "    def test_doble(self):\n"
            "        self.assertEqual(datos.fn.doble(2), 4)\n"
        )
        res = tools.insertar_test(ctx, "tests/test_m.py", "TestM", "doble", codigo)
        self.assertTrue(res["ok"], res)
        self.assertEqual(len(res["normalizaciones"]), 3)
        text = ctx.read_text("tests/test_m.py")
        self.assertIn("self.assertEqual(doble(2), 4)", text)
        self.assertNotIn("datos.fn", text)
        self.assertEqual(text.count("import unittest"), 1)


def _dev_tools():
    import importlib.util

    spec = importlib.util.spec_from_file_location("dev_tools_h010", REPO / "domains" / "dev_python" / "tools.py")
    tools = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tools)
    return tools


class H010Test(unittest.TestCase):
    def setUp(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        self.tools = _dev_tools()
        self.ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_h010_")))
        write_file(self.ctx, "tests/test_m.py", (
            "import unittest\n\nfrom pkg.m import a, b\n\n\nclass TestM(unittest.TestCase):\n"
            "    def test_a1(self):\n        self.assertEqual(a(1), 2)\n\n"
            "    def test_a2(self):\n        self.assertEqual(a(2), 4)\n\n"
            "    def test_b1(self):\n        self.assertEqual(b(1), 1)\n"
        ))

    def test_at_most_three_tests_are_kept(self):
        codigo = "\n\n".join(f"def test_a_extra{i}(self):\n    self.assertEqual(a({i}), {2 * i})" for i in range(5))
        res = self.tools.insertar_test(self.ctx, "tests/test_m.py", "TestM", "a", codigo)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["metodos"], ["test_a_extra0", "test_a_extra1", "test_a_extra2"])
        self.assertIn("se conservan los 3 primeros tests de 5", res["normalizaciones"])

    def test_failures_grouped_by_tested_function(self):
        def fallo(nombre):
            return {"test": f"tests.test_m.TestM.{nombre}", "tipo": "fail", "mensaje": "AssertionError: x != y",
                    "traza": [], "impl_archivo": None, "impl_bloque": None, "test_archivo": "tests/test_m.py", "test_bloque": f"TestM.{nombre}"}

        pruebas = {"fallos": [fallo("test_b1"), fallo("test_a1"), fallo("test_a2")]}
        funciones = [{"nombre": "a"}, {"nombre": "b"}]
        elegido = self.tools.elegir_fallo(self.ctx, pruebas, [], funciones)
        self.assertEqual((elegido["grupo"], elegido["grupo_tamano"]), ("a", 2))  # el grupo más numeroso primero
        self.assertEqual(elegido["otros_fallos"], [{"test": "test_a2", "mensaje": "AssertionError: x != y"}])
        self.assertEqual(self.tools.elegir_fallo(self.ctx, pruebas, ["a"], funciones)["grupo"], "b")  # luego el menos intentado
        self.assertIsNone(self.tools.elegir_fallo(self.ctx, {"fallos": []}, [], funciones))

    def test_condition_syntax_from_other_languages_is_normalized(self):
        res = self.tools.construir_celula_regla(
            self.ctx, "descuento_maximo", "x",
            [{"clave": "descuento.total", "tipo": "number", "ejemplo": 10}, {"clave": "pedido.total", "tipo": "number", "ejemplo": 100},
             {"clave": "pedido.bloqueado", "tipo": "boolean", "ejemplo": False}],
            "(descuento.total == 0) || ((descuento.total / pedido.total) * 100 <= 30) && !pedido.bloqueado",
            "Cumple.", "No cumple.",
        )
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["resultado_ejemplo"])
        self.assertIn("or", res["normalizaciones"][0])

    def test_max_tokens_roles_are_validated(self):
        from braincontext import SpecError

        domain = load_domain(REPO / "domains" / "dev_python")
        self.assertEqual(domain.max_tokens, {"codigo": 1024})
        from .helpers import make_domain

        root = make_domain([{"id": "n"}], entry="n")
        meta = json.loads((root / "domain.json").read_text())
        meta["max_tokens"] = {"codigo": 100}
        (root / "domain.json").write_text(json.dumps(meta))
        with self.assertRaises(SpecError) as ctx:
            load_domain(root)
        self.assertIn("max_tokens: el rol 'codigo' no está en 'models'", "\n".join(ctx.exception.errors))


class H011Test(unittest.TestCase):
    def setUp(self):
        self.tools = _dev_tools()

    def test_float_assert_equal_becomes_almost_equal(self):
        text = (
            "def test_x(self):\n"
            "    self.assertEqual(f(1), 0.15)\n"
            "    self.assertEqual(g('añadir'),\n"
            "                     -2.5)\n"
            "    self.assertEqual(h(2), 4)\n"
            "    self.assertEqual(f(3), 0.1, msg='x')\n"
        )
        fixed, cambios = self.tools.normalizar_decimales(text)
        self.assertEqual(cambios, 3)
        self.assertIn("self.assertAlmostEqual(f(1), 0.15, places=6)", fixed)
        self.assertIn("self.assertAlmostEqual(g('añadir'),\n                     -2.5, places=6)", fixed)
        self.assertIn("self.assertEqual(h(2), 4)", fixed)  # enteros: sin cambios
        self.assertIn("self.assertAlmostEqual(f(3), 0.1, msg='x', places=6)", fixed)
        compile(fixed, "<t>", "exec")

    def test_untried_groups_are_reported(self):
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp()))
        pruebas = {"fallos": [
            {"test": "t.T.test_a", "impl_archivo": "pkg/m.py", "impl_bloque": "a", "mensaje": "E"},
            {"test": "t.T.test_b", "impl_archivo": "pkg/m.py", "impl_bloque": "b", "mensaje": "E"},
        ]}
        self.assertEqual(self.tools.elegir_fallo(ctx, pruebas, [], None)["grupos_sin_intentar"], 2)
        self.assertEqual(self.tools.elegir_fallo(ctx, pruebas, ["a"], None)["grupos_sin_intentar"], 1)
        self.assertEqual(self.tools.elegir_fallo(ctx, pruebas, ["a", "b"], None)["grupos_sin_intentar"], 0)


class H012Test(unittest.TestCase):
    def setUp(self):
        self.tools = _dev_tools()

    def test_datos_paths_and_imports_are_removed(self):
        codigo = "import datos\nfrom datos.fn import x\ndef test_a(self):\n    self.assertEqual(datos.fn.calcular(2), datos.fn.esperado)\n"
        fixed, cambios = self.tools.quitar_datos(codigo)
        self.assertEqual(fixed, "def test_a(self):\n    self.assertEqual(calcular(2), esperado)\n")
        self.assertEqual(len(cambios), 2)

    def test_datos_defined_by_the_code_is_kept(self):
        for codigo in (
            "def resumir(datos):\n    return datos.total\n",
            "def f():\n    datos = cargar()\n    return datos.total\n",
            "from modelo import datos\n\ndef f():\n    return datos.total\n",
        ):
            with self.subTest(codigo=codigo):
                self.assertEqual(self.tools.quitar_datos(codigo), (codigo, []))

    def test_return_contract_is_required_with_units(self):
        def plan(devuelve, firma="descuento(total: float) -> float"):
            return self.tools.validar_plan(None, paquete="tienda", modulos=[{"nombre": "precios", "funciones": [
                {"nombre": "descuento", "firma": firma, "descripcion": "x", "devuelve": devuelve, "ejemplos": []}]}])

        self.assertIn("falta 'devuelve'", plan("")["errores"][0])
        self.assertIn("no indica la unidad", plan("el descuento calculado")["errores"][0])
        ok = plan("importe del descuento en euros")
        self.assertTrue(ok["ok"], ok["errores"])
        self.assertEqual(ok["funciones"][0]["devuelve"], "importe del descuento en euros")
        self.assertTrue(plan("True si el pedido es válido", firma="descuento(total: float) -> bool")["ok"])  # no numérico: sin unidad
