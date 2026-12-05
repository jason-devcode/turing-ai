"""Flujo completo de dev_python con un LLM simulado (sin Ollama)."""

import json
import re
import tempfile
import textwrap
import unittest
from pathlib import Path

from braincontext import Engine, load_domain

from .helpers import datos_de, json_a_texto

REPO = Path(__file__).resolve().parent.parent

PLAN = {
    "paquete": "calculos",
    "descripcion": "Operaciones de ejemplo",
    "arquetipo": "biblioteca",
    "mensaje_orden_no_valida": "",
    "ordenes": [],
    "modulos": [{
        "nombre": "aritmetica",
        "proposito": "operaciones",
        "funciones": [
            {"nombre": "doble", "tipo": "calculo", "efecto": "", "seccion": "", "firma": "doble(x: int) -> int", "descripcion": "Devuelve 2*x.", "devuelve": "el doble de x, en unidades", "formula": "x * 2", "ejemplos": ["doble(2) -> 4"]},
            {"nombre": "sumar", "tipo": "calculo", "efecto": "", "seccion": "", "firma": "def sumar(a: int, b: int) -> int:", "descripcion": "Suma a y b.", "devuelve": "la suma de a y b, en unidades", "formula": "a + b", "ejemplos": ["sumar(1, 2) -> 3"]},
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
        self.review_inputs: list[dict] = []
        self.review_problem_first = False
        self.plan_inputs: list[dict] = []

    def complete_text(self, system, user):
        return json_a_texto(self.complete_json(system, user, None))  # ADR 0031: mismas respuestas, formato de texto

    def complete_json(self, system, user, schema):
        datos = datos_de(user)
        if "arquitecto" in system:
            self.calls.append("plan")
            self.plan_inputs.append(datos)
            if self.plan_errors_first and not datos.get("plan.errores"):
                return json.dumps({**PLAN, "paquete": "json"})  # choca con la biblioteca estándar
            return json.dumps(PLAN)
        if "Revisa UNA función" in system:
            self.calls.append("revision")
            self.review_inputs.append(datos)
            if self.review_problem_first and not datos.get("revision.problemas") and len(self.review_inputs) == 1:
                return json.dumps({"problemas": [{"tipo": "falta_parametro", "detalle": "necesita el dato x del contexto"}, {"tipo": "unidades", "detalle": ""}]})
            return json.dumps({"problemas": []})
        if "ejemplos de UNA función" in system:
            self.calls.append("ejemplos")
            nombre = datos["fn.nombre"]
            return json.dumps({"ejemplos": {"doble": ["doble(2) -> 2 * 2"], "sumar": ["sumar(1, 2) -> 1 + 2"]}[nombre]})
        if "tests unittest de UNA función" in system:
            self.calls.append("test")
            nombre = datos["fn.nombre"]
            casos = {"doble": "self.assertEqual(doble(2), 4)", "sumar": "self.assertEqual(sumar(1, 2), 3)"}
            return json.dumps({"codigo": f"def test_{nombre}(self):\n    {casos[nombre]}\n", "imports": []})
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
        if "escenarios de uso" in system:
            self.calls.append("escenarios")
            return json.dumps({"escenarios": getattr(self, "escenarios", [])})  # ADR 0033: sin escenarios salvo que el test los dé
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
        self.assertEqual(llm.calls, ["plan", "test", "test"] + ["impl"] * 6 + ["regla"])  # ADR 0023/0038: 3 candidatas por función; sin escenarios en una biblioteca (ADR 0034)
        self.assertIn("Tests: 2/2 pasan", result.conclusions[-1].text)

    def test_plan_errors_are_fed_back(self):
        llm = FakeDevLLM(plan_errors_first=True)
        _, result = self.run_flow(llm)
        self.assertEqual(llm.calls[:3], ["plan", "plan", "test"])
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
        self.assertEqual(llm.calls.count("reparar"), 4)  # 2 vueltas × 2 candidatas (ADR 0038)
        self.assertIn("no arregló tests.test_aritmetica.TestAritmetica.test_doble", llm.repair_inputs[2]["correccion.descartados"][0])  # 2.ª vuelta (2 candidatas por vuelta)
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
        self.assertEqual(codigo.calls, ["test", "test"] + ["impl"] * 6)  # ADR 0038: 3 candidatas por función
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
                {"nombre": "aplicarIVA", "firma": "aplicarIVA(precio: float) -> float", "descripcion": "", "devuelve": "precio con IVA en euros", "ejemplos": ["aplicarIVA(100.0) -> 121.0"]},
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
    def test_imports_and_wrapping_class_are_normalized_but_datos_is_rejected(self):
        import importlib.util

        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        spec = importlib.util.spec_from_file_location("dev_tools2", REPO / "domains" / "dev_python" / "tools.py")
        tools = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tools)
        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_ins_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/m.py", "def doble(x):\n    return x * 2\n")
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_m.py", "import unittest\n\nfrom pkg.m import doble\n\n\nclass TestM(unittest.TestCase):\n    pass\n")
        bien = "import unittest\nfrom pkg.m import doble\n\nclass TestDoble(unittest.TestCase):\n    def test_doble(self):\n        self.assertEqual(doble(2), 4)\n"
        res = tools.insertar_test(ctx, "tests/test_m.py", "TestM", "doble", bien)
        self.assertTrue(res["ok"], res)
        self.assertEqual(len(res["normalizaciones"]), 2)  # imports y clase envolvente
        mal = "def test_doble_2(self):\n    self.assertEqual(datos.fn.doble(3), 6)\n"
        res = tools.insertar_test(ctx, "tests/test_m.py", "TestM", "doble", mal)
        self.assertFalse(res["ok"])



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
        write_file(self.ctx, "pkg/__init__.py", "")
        write_file(self.ctx, "pkg/m.py", "def a(x):\n    return x * 2\n\n\ndef b(x):\n    return x\n")
        write_file(self.ctx, "tests/__init__.py", "")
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
        self.assertEqual(domain.max_tokens, {"lenguaje": 4096, "codigo": 4096})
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

    def test_undefined_datos_is_reported_by_ruff(self):
        """ADR 0029: ya no se reescribe 'datos.'; ruff lo detecta como nombre sin definir."""
        from braincontext.codetools import validar_python

        _, errores = validar_python("def f():\n    return datos.fn.calcular(2)\n", "pkg/m.py")
        self.assertEqual([(e["codigo"], e["mensaje"]) for e in errores], [("F821", "Undefined name `datos`")])

    def test_datos_defined_by_the_code_is_valid(self):
        from braincontext.codetools import validar_python

        for codigo in ("def resumir(datos):\n    return datos.total\n", "def f():\n    datos = {}\n    return datos\n"):
            with self.subTest(codigo=codigo):
                self.assertEqual(validar_python(codigo, "pkg/m.py")[1], [])

    def test_return_contract_is_required_with_units(self):
        def plan(devuelve, firma="descuento(total: float) -> float"):
            return self.tools.validar_plan(None, paquete="tienda", modulos=[{"nombre": "precios", "funciones": [
                {"nombre": "descuento", "firma": firma, "descripcion": "x", "devuelve": devuelve, "ejemplos": ["descuento(10.0) -> 1.0"]}]}])

        self.assertIn("falta 'devuelve'", plan("")["errores"][0])
        self.assertIn("no indica la unidad", plan("el descuento calculado")["errores"][0])
        ok = plan("importe del descuento en euros")
        self.assertTrue(ok["ok"], ok["errores"])
        self.assertEqual(ok["funciones"][0]["devuelve"], "importe del descuento en euros")
        self.assertTrue(plan("True si el pedido es válido", firma="descuento(total: float) -> bool")["ok"])  # no numérico: sin unidad


class H013Test(unittest.TestCase):
    def setUp(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        self.tools = _dev_tools()
        self.ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_h013_")))
        write_file(self.ctx, "pkg/__init__.py", "")
        write_file(self.ctx, "pkg/precios.py", "def iva(x: float) -> float:\n    return x * 0.21\n")
        write_file(self.ctx, "pkg/pedido.py", '"""Pedido."""\n\n\ndef total(x: float) -> float:\n    raise NotImplementedError\n\n\ndef envio() -> float:\n    return 5.0\n')
        self.funciones = [
            {"nombre": "iva", "archivo": "pkg/precios.py", "firma": "iva(x: float) -> float", "devuelve": "importe del IVA en euros"},
            {"nombre": "total", "archivo": "pkg/pedido.py", "firma": "total(x: float) -> float", "devuelve": "total en euros"},
            {"nombre": "envio", "archivo": "pkg/pedido.py", "firma": "envio() -> float", "devuelve": "coste de envío en euros"},
        ]

    def test_catalog_lists_other_functions_with_imports(self):
        lines = self.tools.catalogo(self.funciones, excluir="total")
        self.assertEqual(lines, [
            "from pkg.precios import iva  # iva(x: float) -> float — importe del IVA en euros",
            "from pkg.pedido import envio  # envio() -> float — coste de envío en euros",
        ])

    def test_imports_from_other_modules_are_added(self):
        codigo = "def total(x: float) -> float:\n    return x + iva(x) + envio()\n"
        res = self.tools.implementar_funcion(self.ctx, "pkg/pedido.py", "total", codigo, funciones=self.funciones)
        self.assertTrue(res["ok"], res)
        text = self.ctx.read_text("pkg/pedido.py")
        self.assertIn("from pkg.precios import iva\n", text)
        self.assertNotIn("import envio", text)  # mismo módulo: sin import
        import importlib, sys
        sys.path.insert(0, str(self.ctx.project_root))
        try:
            mod = importlib.import_module("pkg.pedido")
            self.assertAlmostEqual(mod.total(100.0), 126.0)
        finally:
            sys.path.remove(str(self.ctx.project_root))
            for name in [m for m in sys.modules if m == "pkg" or m.startswith("pkg.")]:
                del sys.modules[name]

    def test_redefining_a_system_function_is_rejected(self):
        codigo = "def total(x: float) -> float:\n    def iva(y):\n        return y * 0.2\n    return x + iva(x)\n"
        res = self.tools.implementar_funcion(self.ctx, "pkg/pedido.py", "total", codigo, funciones=self.funciones)
        self.assertFalse(res["ok"])
        self.assertIn("no redefinas iva dentro de total: ya existe en pkg.precios", res["error"])


class H013RobustnessTest(H013Test):
    def test_import_lines_are_cleaned(self):
        lineas = [
            "from pkg.pedido import envio  # envio() -> float — coste",  # propio módulo: circular
            "from pkg.precios import iva  # iva(x) — importe",            # comentario fuera
            "from pkg.precios import iva",                                # duplicado
            "import math",
            "no es un import",
        ]
        self.assertEqual(self.tools._limpiar_imports(self.ctx, "pkg/pedido.py", lineas), ["from pkg.precios import iva", "import math"])

    def test_correction_pointing_to_non_function_block_does_not_crash(self):
        info = {"ok": True, "impl_archivo": "pkg/pedido.py", "impl_bloque": "__doc__", "impl_codigo": '"""Pedido."""\n', "impl_hash": "x"}
        res = self.tools.aplicar_correccion(self.ctx, info, "implementacion", "def total(x):\n    return x\n", [], self.funciones)
        self.assertFalse(res["ok"])
        self.assertIn("no es una función", res["error"])

    def test_signature_name_follows_function_name(self):
        plan = self.tools.validar_plan(None, paquete="tienda", modulos=[{"nombre": "precios", "funciones": [
            {"nombre": "calcular_subtotal", "firma": "subtotal(lineas: list) -> float", "descripcion": "x", "devuelve": "importe en euros", "ejemplos": ["calcular_subtotal([1.0, 2.0]) -> 3.0"]}]}])
        self.assertTrue(plan["ok"], plan["errores"])
        self.assertEqual(plan["funciones"][0]["firma"], "calcular_subtotal(lineas: list) -> float")

    def test_unexpected_tool_exceptions_become_tool_errors(self):
        from braincontext.tools import ToolError, ToolRegistry

        registry = ToolRegistry()
        registry.register("roto", lambda ctx: 1 / 0)
        with self.assertRaises(ToolError) as ctx:
            registry.call("roto", self.ctx, {})
        self.assertIn("ZeroDivisionError", str(ctx.exception))


class PlanDuplicatesTest(unittest.TestCase):
    def test_identical_duplicates_are_kept_once_in_most_related_module(self):
        tools = _dev_tools()
        fn = {"nombre": "calcular_descuento_volumen", "firma": "calcular_descuento_volumen(subtotal: float) -> float", "descripcion": "x", "devuelve": "descuento en euros", "ejemplos": ["calcular_descuento_volumen(100.0) -> 5.0"]}
        plan = tools.validar_plan(None, paquete="tienda", modulos=[
            {"nombre": "precio_linea", "funciones": [dict(fn), {"nombre": "subtotal", "firma": "subtotal(p: float) -> float", "descripcion": "x", "devuelve": "importe en euros", "ejemplos": ["subtotal(1.0) -> 1.0"]}]},
            {"nombre": "descuentos", "funciones": [dict(fn, firma="descuento_volumen(subtotal: float) -> float")]},
        ])
        self.assertTrue(plan["ok"], plan["errores"])
        self.assertEqual([(f["modulo"], f["nombre"]) for f in plan["funciones"]], [("precio_linea", "subtotal"), ("descuentos", "calcular_descuento_volumen")])
        self.assertTrue(any("repetida en 2 módulos" in n for n in plan["normalizaciones"]))

    def test_duplicates_with_different_signatures_are_still_an_error(self):
        tools = _dev_tools()
        plan = tools.validar_plan(None, paquete="tienda", modulos=[
            {"nombre": "a", "funciones": [{"nombre": "f", "firma": "f(x: int) -> int", "descripcion": "", "devuelve": "número de unidades", "ejemplos": ["f(1) -> 1"]}]},
            {"nombre": "b", "funciones": [{"nombre": "f", "firma": "f(x: int, y: int) -> int", "descripcion": "", "devuelve": "número de unidades", "ejemplos": ["f(1, 2) -> 3"]}]},
        ])
        self.assertFalse(plan["ok"])
        self.assertIn("función duplicada", plan["errores"][0])


class H014Test(unittest.TestCase):
    def setUp(self):
        self.tools = _dev_tools()

    def test_examples_are_parsed_and_invalid_ones_reported(self):
        fn = {"nombre": "iva", "firma": "iva(base: float, tipo: float = 0.21) -> float"}
        res = self.tools.validar_ejemplos(None, fn, ["iva(100.0) -> 100.0 * 0.21", "iva(100, tipo=0.1) => 100 * 0.1", "iva(-1.0) → ValueError", "iva(x) -> 3"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["casos"], [
            {"llamada": "iva(100.0)", "esperado": 21.0, "formula": "100.0 * 0.21"},
            {"llamada": "iva(100, tipo=0.1)", "esperado": 10.0, "formula": "100 * 0.1"},
            {"llamada": "iva(-1.0)", "excepcion": "ValueError"},
        ])
        self.assertIn("valores literales", res["descartados"][0])
        bad = self.tools.validar_ejemplos(None, fn, ["iva(", "otra(1) -> 2"])
        self.assertFalse(bad["ok"])
        self.assertIn("ningún ejemplo válido", bad["error"])

    def test_tests_are_generated_without_llm_and_run(self):
        from braincontext.codetools import run_tests, write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_h014_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/precios.py", "def iva(base: float) -> float:\n    if base < 0:\n        raise ValueError('negativo')\n    return round(base * 0.21, 2)\n")
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_precios.py", "import unittest\n\nfrom pkg.precios import iva\n\n\nclass TestPrecios(unittest.TestCase):\n    pass\n")
        fn = {"nombre": "iva", "test_archivo": "tests/test_precios.py", "test_clase": "TestPrecios",
              "casos": [{"llamada": "iva(100.0)", "esperado": 21.0}, {"llamada": "iva(10)", "esperado": 2.1}, {"llamada": "iva(-1)", "excepcion": "ValueError"}]}
        res = self.tools.tests_desde_ejemplos(ctx, fn)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["metodos"], ["test_iva_ejemplo_1", "test_iva_ejemplo_2", "test_iva_ejemplo_3"])
        pruebas = run_tests(ctx)
        self.assertEqual((pruebas["ok"], pruebas["total"]), (True, 3))
        self.assertFalse(self.tools.tests_desde_ejemplos(ctx, {"nombre": "x", "casos": []})["ok"])

    def test_plan_tests_cannot_be_modified_by_corrections(self):
        info = {"ok": True, "test_archivo": "tests/t.py", "test_bloque": "TestP.test_iva_ejemplo_2", "test_hash": "x"}
        res = self.tools.aplicar_correccion(None, info, "test", "def test_iva_ejemplo_2(self):\n    self.assertTrue(True)\n")
        self.assertFalse(res["ok"])
        self.assertIn("sale del contexto del usuario", res["error"])

    def test_plan_examples_are_kept_as_guidance(self):
        # ADR 0023: los ejemplos del plan vuelven a ser orientativos (texto sin validar) para escribir_test.
        plan = self.tools.validar_plan(None, paquete="tienda", modulos=[{"nombre": "precios", "funciones": [{
            "nombre": "iva", "firma": "iva(base: float) -> float", "descripcion": "x", "devuelve": "importe del IVA en euros",
            "ejemplos": ["iva(100.0) -> 21.0", "texto libre sin formato"]}]}])
        self.assertTrue(plan["ok"], plan["errores"])
        self.assertEqual(plan["funciones"][0]["ejemplos"], ["iva(100.0) -> 21.0", "texto libre sin formato"])
        self.assertEqual(plan["funciones"][0]["casos"], [])

class H015Test(unittest.TestCase):
    def setUp(self):
        self.tools = _dev_tools()

    def test_formula_results_are_computed_by_the_engine(self):
        fn = {"nombre": "iva", "firma": "iva(subtotal: float, descuento: float) -> float"}
        res = self.tools.validar_ejemplos(None, fn, [
            "iva(100.0, 5.0) -> (100.0 - 5.0) * 0.21", "iva(100.0, 10.0) -> round((100.0 - 10.0) * 0.21, 2)", "iva(1.0, 0.0) -> subtotal * 0.21",
        ])
        self.assertTrue(res["ok"])
        self.assertEqual([c["esperado"] for c in res["casos"]], [19.95, 18.9])
        self.assertEqual(res["casos"][0]["formula"], "(100.0 - 5.0) * 0.21")
        self.assertIn("solo puede usar números ('subtotal'", res["descartados"][0])

    def test_plan_no_longer_carries_examples_and_normalizes_duplicates(self):
        plan = self.tools.validar_plan(None, paquete="tienda", modulos=[
            {"nombre": "descuentos", "funciones": [{"nombre": "volumen", "firma": "volumen(u: int) -> float", "descripcion": "", "devuelve": "porcentaje entre 0 y 100"}]},
            {"nombre": "descuentos", "funciones": [{"nombre": "cupon", "firma": "cupon(c: str) -> float", "descripcion": "", "devuelve": "porcentaje entre 0 y 100"}]},
        ], reglas=[{"id": "volumen", "descripcion": "a"}, {"id": "maximo", "descripcion": "b"}, {"id": "maximo", "descripcion": "c"}])
        self.assertTrue(plan["ok"], plan["errores"])
        self.assertEqual([(f["modulo"], f["nombre"], f["casos"]) for f in plan["funciones"]], [("descuentos", "volumen", []), ("descuentos", "cupon", [])])
        self.assertEqual([r["id"] for r in plan["reglas"]], ["regla_volumen", "maximo"])
        self.assertEqual(len(plan["normalizaciones"]), 3)

    def test_generated_test_shows_formula_and_uses_two_decimals(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_h015_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/p.py", "def iva(s, d):\n    return round((s - d) * 0.21, 2)\n")
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_p.py", "import unittest\n\nfrom pkg.p import iva\n\n\nclass TestP(unittest.TestCase):\n    pass\n")
        fn = {"nombre": "iva", "test_archivo": "tests/test_p.py", "test_clase": "TestP",
              "casos": [{"llamada": "iva(100.0, 5.0)", "esperado": 19.95, "formula": "(100.0 - 5.0) * 0.21"}]}
        self.assertTrue(self.tools.tests_desde_ejemplos(ctx, fn)["ok"])
        text = ctx.read_text("tests/test_p.py")
        self.assertIn("# 19.95 = (100.0 - 5.0) * 0.21\n        self.assertAlmostEqual(iva(100.0, 5.0), 19.95, places=2)", text)


class H016Test(unittest.TestCase):
    def test_decimal_results_must_be_formulas(self):
        tools = _dev_tools()
        fn = {"nombre": "iva", "firma": "iva(base: float, descuento: float = 0.0) -> float"}
        res = tools.validar_ejemplos(None, fn, [
            "iva(10.5) -> 2.15",                  # decimal a mano: rechazado
            "iva(10.5) -> 10.5 * 0.21",           # fórmula: aceptado
            "iva(0.0) -> 0.0",                    # cero: aceptado
            "iva(7.0, 7.0) -> 7.0",               # igual a un argumento: aceptado
            "iva(-1.0) -> ValueError",            # excepción: aceptado
        ])
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["casos"]), 4)
        self.assertIn("número escrito a mano", res["descartados"][0])
        self.assertFalse(tools.validar_ejemplos(None, fn, ["iva(10.5) -> 2.15"])["ok"])

    def test_integer_and_boolean_functions_accept_literals(self):
        tools = _dev_tools()
        self.assertTrue(tools.validar_ejemplos(None, {"nombre": "contar", "firma": "contar(xs: list) -> int"}, ["contar([1, 2, 3]) -> 3"])["ok"])
        self.assertTrue(tools.validar_ejemplos(None, {"nombre": "valido", "firma": "valido(x: float) -> bool"}, ["valido(5.0) -> True"])["ok"])


class FormulaUsesArgumentsTest(unittest.TestCase):
    def test_formula_must_use_call_numbers(self):
        tools = _dev_tools()
        fn = {"nombre": "subtotal", "firma": "subtotal(precios: list) -> float"}
        res = tools.validar_ejemplos(None, fn, [
            "subtotal([10.0, 20.0]) -> (100.0 - 5.0) * 0.21",   # fórmula copiada: no usa 10 ni 20
            "subtotal([10.0, 20.0]) -> 10.0 + 20.0",
            "subtotal([]) -> 0.0",
        ])
        self.assertTrue(res["ok"])
        self.assertEqual([c["esperado"] for c in res["casos"]], [30.0, 0.0])
        self.assertIn("no usa ningún número de la llamada", res["descartados"][0])


class H018Test(unittest.TestCase):
    def setUp(self):
        self.tools = _dev_tools()

    def test_accented_names_follow_the_plan(self):
        codigo = "def test_x(self):\n    self.assertEqual(calcular_subtotal_línea(1.5, 50), 75.0)\n    línea = 3\n"
        fixed, cambios = self.tools.normalizar_nombres(codigo, {"calcular_subtotal_linea"})
        self.assertIn("calcular_subtotal_linea(1.5, 50)", fixed)
        self.assertIn("línea = 3", fixed)  # no es un nombre del plan: no se toca
        self.assertEqual(cambios, ["nombre 'calcular_subtotal_línea' → 'calcular_subtotal_linea'"])

    def test_accented_function_calls_are_rejected_with_an_error(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_h018_")))
        write_file(ctx, "tests/test_p.py", "import unittest\n\n\nclass TestP(unittest.TestCase):\n    pass\n")
        codigo = "def test_subtotal(self):\n    self.assertEqual(calcular_subtotal_línea(1.5, 50), 75.0)\n"
        res = self.tools.insertar_test(ctx, "tests/test_p.py", "TestP", "calcular_subtotal_linea", codigo)
        self.assertFalse(res["ok"])
        self.assertIn("calcular_subtotal_linea", res["error"])



class H019Test(unittest.TestCase):
    def _plan(self):
        return _dev_tools().validar_plan(None, PLAN["paquete"], PLAN["modulos"], PLAN["reglas_negocio"], PLAN["descripcion"])

    def _run(self, estrategia):
        llm = FakeDevLLM()
        project = Path(tempfile.mkdtemp(prefix="bc_h019_")) / "proyecto"
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        result = Engine(domain, llm=llm).run(
            {"contexto.texto": "Un sistema de cálculos sencillos.", "plan": self._plan(), "estrategia.tests": estrategia}, entry="desde_plan"
        )
        return llm, project, result

    def test_desde_plan_skips_planning_with_llm_strategy(self):
        llm, project, result = self._run("llm")
        self.assertNotIn("plan", llm.calls)
        self.assertEqual(llm.calls.count("test"), 2)
        self.assertTrue(result.facts["pruebas.ok"])
        self.assertIn("def test_doble(self):", (project / "tests/test_aritmetica.py").read_text())

    def test_desde_plan_with_examples_strategy(self):
        llm, project, result = self._run("ejemplos")
        self.assertEqual(llm.calls.count("ejemplos"), 2)
        self.assertNotIn("test", llm.calls)
        self.assertTrue(result.facts["pruebas.ok"])
        self.assertIn("def test_doble_ejemplo_1(self):", (project / "tests/test_aritmetica.py").read_text())

    def test_default_strategy_is_llm(self):
        self.assertEqual(load_domain(REPO / "domains" / "dev_python").facts["estrategia.tests"], "llm")

    def test_live_trace_can_be_filtered_by_kind(self):
        import io
        from contextlib import redirect_stdout

        from braincontext import EngineConfig

        domain = load_domain(REPO / "domains" / "config_audit")
        buf = io.StringIO()
        with redirect_stdout(buf):
            Engine(domain, config=EngineConfig(live_trace=True, trace_kinds=frozenset({"conclusion"}))).run()
        lineas = buf.getvalue().strip().splitlines()
        self.assertEqual(len(lineas), 3)
        self.assertTrue(all("] conclusion " in l for l in lineas))



class H020Test(unittest.TestCase):
    def _run(self, llm, revision="si"):
        project = Path(tempfile.mkdtemp(prefix="bc_h020_")) / "proyecto"
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        return Engine(domain, llm=llm).run({"contexto.texto": "Un sistema de cálculos sencillos con reglas.", "estrategia.revision": revision})

    def test_review_problems_trigger_replanning_with_feedback(self):
        llm = FakeDevLLM()
        llm.review_problem_first = True
        result = self._run(llm)
        self.assertEqual(llm.calls[:4], ["plan", "revision", "revision", "plan"])
        self.assertEqual(llm.plan_inputs[1]["revision.problemas"], ["doble: falta_parametro — necesita el dato x del contexto"])  # sin detalle: descartado
        self.assertEqual(result.facts["fase_plan.loop.iteraciones"], 2)
        self.assertTrue(result.facts["revision.ok"])
        self.assertTrue(result.facts["pruebas.ok"])

    def test_review_can_be_disabled(self):
        llm = FakeDevLLM()
        self._run(llm, revision="no")
        self.assertNotIn("revision", llm.calls)

    def test_review_never_blocks_construction(self):
        class Quisquilloso(FakeDevLLM):
            def complete_json(self, system, user, schema):
                if "Revisa UNA función" in system:
                    self.calls.append("revision")
                    return json.dumps({"problemas": [{"tipo": "nombre_confuso", "detalle": "siempre encuentra algo"}]})
                return super().complete_json(system, user, schema)

        llm = Quisquilloso()
        result = self._run(llm)
        self.assertEqual(llm.calls.count("plan"), 3)
        self.assertFalse(result.facts["revision.ok"])
        self.assertTrue(result.facts["estructura.ok"])  # se construye con el último plan válido
        self.assertTrue(result.facts["pruebas.ok"])


class H020RecoveryTest(H020Test):
    def test_last_valid_plan_is_recovered_if_replanning_breaks_it(self):
        class Rompe(FakeDevLLM):
            def complete_json(self, system, user, schema):
                if "Revisa UNA función" in system:
                    self.calls.append("revision")
                    return json.dumps({"problemas": [{"tipo": "falta_parametro", "detalle": "falso positivo"}]})
                if "arquitecto" in system and self.calls.count("plan") >= 1:
                    self.calls.append("plan")
                    return json.dumps({**PLAN, "paquete": "json"})  # replanificación inválida
                return super().complete_json(system, user, schema)

        llm = Rompe()
        result = self._run(llm)
        self.assertEqual(llm.calls.count("plan"), 3)
        self.assertTrue(result.facts["plan.ok"])
        self.assertEqual(result.facts["plan.paquete"], "calculos")  # el primer plan, el único válido
        self.assertTrue(result.facts["pruebas.ok"])
        self.assertIn("Se recupera el último plan válido", result.report())


class ReviewDefaultTest(unittest.TestCase):
    def test_review_is_disabled_by_default(self):
        self.assertEqual(load_domain(REPO / "domains" / "dev_python").facts["estrategia.revision"], "no")


class H021Test(unittest.TestCase):
    def test_function_limit_is_enforced(self):
        tools = _dev_tools()
        plan = tools.validar_plan(None, PLAN["paquete"], PLAN["modulos"], PLAN["reglas_negocio"], PLAN["descripcion"], max_funciones=1)
        self.assertFalse(plan["ok"])
        self.assertIn("como máximo 1 función(es) y el plan tiene 2 (['doble', 'sumar'])", plan["errores"][0])
        self.assertTrue(tools.validar_plan(None, PLAN["paquete"], PLAN["modulos"], PLAN["reglas_negocio"], "", max_funciones=2)["ok"])
        self.assertTrue(tools.validar_plan(None, PLAN["paquete"], PLAN["modulos"], PLAN["reglas_negocio"], "", max_funciones=None)["ok"])

    def test_limit_reaches_the_planner(self):
        llm = FakeDevLLM()
        project = Path(tempfile.mkdtemp(prefix="bc_h021_")) / "proyecto"
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        result = Engine(domain, llm=llm).run({"contexto.texto": "Una sola función de ejemplo.", "limites.funciones": 1})
        self.assertEqual(llm.plan_inputs[0]["limites.funciones"], 1)
        self.assertEqual(llm.calls.count("plan"), 3)  # el plan simulado tiene 2 funciones: se rechaza
        self.assertFalse(result.facts["plan.ok"])
        self.assertIn("como máximo 1", result.facts["plan.errores"][0])

    def test_example_context_exists(self):
        texto = (REPO / "domains" / "dev_python" / "ejemplos" / "n1_precio_con_iva.md").read_text()
        self.assertIn("21 %", texto)


class H021RuleKeysTest(unittest.TestCase):
    def test_key_without_entity_gets_entrada_prefix(self):
        from braincontext.tools import ToolContext

        tools = _dev_tools()
        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_h021r_")))
        res = tools.construir_celula_regla(
            ctx, "precio_no_negativo", "El precio sin IVA nunca puede ser negativo.",
            [{"clave": "precio_sin_iva", "tipo": "number", "ejemplo": 100}],
            "precio_sin_iva >= 0", "El precio es válido.", "El precio no puede ser negativo.",
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["normalizaciones"], ["precio_sin_iva → entrada.precio_sin_iva"])
        celda = json.loads(ctx.read_text("brain/cells/precio_no_negativo.json"))
        self.assertEqual(celda["checks"][0]["expr"], "entrada.precio_sin_iva >= 0")


class H021Level2Test(unittest.TestCase):
    def test_variant_functions_are_merged_when_over_limit(self):
        tools = _dev_tools()
        f = lambda n, d, r="float": {"nombre": n, "firma": f"{n}(precio: float) -> {r}", "descripcion": d, "devuelve": "precio en euros" if r == "float" else "None"}
        modulos = [
            {"nombre": "precio_con_iva", "funciones": [f("calcular_con_iva", "Calcula el precio con IVA."), f("calcular_con_iva_negativo", "Si el precio es negativo lanza ValueError.", "None")]},
            {"nombre": "precio_sin_iva", "funciones": [f("calcular_sin_iva", "Calcula el precio sin IVA."), f("calcular_sin_iva_negativo", "Si el precio es negativo lanza ValueError.", "None")]},
        ]
        plan = tools.validar_plan(None, "precio_iva", modulos, [], "", max_funciones=2)
        self.assertTrue(plan["ok"], plan["errores"])
        self.assertEqual([x["nombre"] for x in plan["funciones"]], ["calcular_con_iva", "calcular_sin_iva"])
        self.assertIn("Además: Si el precio es negativo lanza ValueError.", plan["funciones"][0]["descripcion"])
        self.assertEqual(sum("fusionada" in n for n in plan["normalizaciones"]), 2)

    def test_limit_error_counts_all_proposed_functions(self):
        tools = _dev_tools()
        malas = [{"nombre": n, "firma": f"{n}(x: int) -> int", "descripcion": "", "devuelve": ""} for n in ("a", "b", "c")]
        plan = tools.validar_plan(None, "pkg", [{"nombre": "m", "funciones": malas}], [], "", max_funciones=2)
        self.assertFalse(plan["ok"])
        self.assertIn("como máximo 2 función(es) y el plan tiene 3", plan["errores"][0])  # primero, aunque haya otros errores


class H021Level3Test(unittest.TestCase):
    def setUp(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        self.tools = _dev_tools()
        self.root = Path(tempfile.mkdtemp(prefix="bc_n3_"))
        self.ctx = ToolContext(self.root)
        write_file(self.ctx, "tienda/__init__.py", "")
        write_file(self.ctx, "tienda/iva.py", 'def con_iva(p: float) -> float:\n    """IVA."""\n    raise NotImplementedError\n')
        write_file(self.ctx, "tienda/linea.py", 'def total(p: float, n: int) -> float:\n    """Total."""\n    raise NotImplementedError\n')
        self.funciones = [
            {"nombre": "con_iva", "archivo": "tienda/iva.py", "firma": "con_iva(p: float) -> float", "devuelve": "euros"},
            {"nombre": "total", "archivo": "tienda/linea.py", "firma": "total(p: float, n: int) -> float", "devuelve": "euros"},
        ]

    def test_cross_module_imports_are_local_and_unused_ones_dropped(self):
        # con_iva no usa total: el import propuesto se descarta (era la causa del ciclo en la repetición 2)
        res = self.tools.implementar_funcion(self.ctx, "tienda/iva.py", "con_iva", "def con_iva(p: float) -> float:\n    return round(p * 1.21, 2)\n",
                                             imports=["from tienda.linea import total"], funciones=self.funciones)
        self.assertTrue(res["ok"], res)
        self.assertNotIn("import", self.ctx.read_text("tienda/iva.py"))
        res = self.tools.implementar_funcion(self.ctx, "tienda/linea.py", "total", 'def total(p: float, n: int) -> float:\n    """Total."""\n    return con_iva(p * n)\n',
                                             funciones=self.funciones)
        self.assertTrue(res["ok"], res)
        texto = self.ctx.read_text("tienda/linea.py")
        self.assertIn('    """Total."""\n    from tienda.iva import con_iva\n    return con_iva(p * n)', texto)  # dentro de la función, tras el docstring

    def test_mutually_dependent_modules_do_not_create_import_cycles(self):
        import importlib
        import sys

        self.tools.implementar_funcion(self.ctx, "tienda/iva.py", "con_iva",
                                       "def con_iva(p: float) -> float:\n    if p < 0:\n        return total(0, 1)\n    return round(p * 1.21, 2)\n", funciones=self.funciones)
        self.tools.implementar_funcion(self.ctx, "tienda/linea.py", "total", "def total(p: float, n: int) -> float:\n    return con_iva(p * n)\n", funciones=self.funciones)
        sys.path.insert(0, str(self.root))
        try:
            linea = importlib.import_module("tienda.linea")
            self.assertAlmostEqual(linea.total(10.0, 3), 36.3)
        finally:
            sys.path.remove(str(self.root))
            for name in [m for m in sys.modules if m == "tienda" or m.startswith("tienda.")]:
                del sys.modules[name]

    def test_target_is_forced_after_two_ineffective_fixes(self):
        t = "tests.test_linea.TestLinea.test_total"
        impl = f"implementacion en total no arregló {t} (siguió fallando)"
        test = f"test en TestLinea.test_total no arregló {t} (siguió fallando)"
        self.assertEqual(self.tools.objetivo_obligado(None, [impl], t), "cualquiera")
        self.assertEqual(self.tools.objetivo_obligado(None, [impl, impl], t), "reimplementar")  # ADR 0027
        reimpl = f"reimplementacion en total no arregló {t} (siguió fallando)"
        self.assertEqual(self.tools.objetivo_obligado(None, [impl, impl, reimpl], t), "test")
        self.assertEqual(self.tools.objetivo_obligado(None, [test, test], t), "implementacion")
        self.assertEqual(self.tools.objetivo_obligado(None, [impl, impl, reimpl, test, test], t), "cualquiera")
        self.assertEqual(self.tools.objetivo_obligado(None, [impl, impl], "otro.test"), "cualquiera")
        info = {"ok": True, "test": t, "impl_bloque": "total", "impl_codigo": "def total(p, n):\n    return 1\n"}
        res = self.tools.aplicar_correccion(self.ctx, info, "implementacion", "def total(p, n):\n    return 0\n", obligado="test")
        self.assertFalse(res["ok"])
        self.assertIn("es de la implementación, pero hay que corregir el test", res["error"])  # ADR 0041: por el contenido


class NormalizarNombresAsciiTest(unittest.TestCase):
    def test_plain_words_are_not_rewritten(self):
        fixed, cambios = _dev_tools().normalizar_nombres('"""Total de la línea."""\nTotal = total_línea(1)\n', {"total", "total_linea"})
        self.assertEqual(fixed, '"""Total de la línea."""\nTotal = total_linea(1)\n')
        self.assertEqual(cambios, ["nombre 'total_línea' → 'total_linea'"])



class ReimplementarTest(unittest.TestCase):
    def test_reimplementation_from_stub_after_two_ineffective_fixes(self):
        class Terco(FakeDevLLM):
            def __init__(self):
                super().__init__(buggy_impl=True)
                self.reimpl_inputs = []

            def complete_json(self, system, user, schema):
                datos = datos_de(user)
                if "Implementa desde cero" in system:
                    self.calls.append("reimplementar")
                    self.reimpl_inputs.append(datos)
                    return json.dumps({"codigo": "def doble(x: int) -> int:\n    return x * 2\n", "imports": []})
                if "Un test falla" in system:
                    self.calls.append("reparar")
                    return json.dumps({"objetivo": "implementacion", "explicacion": "parche", "codigo": "def doble(x: int) -> int:\n    return x * 4\n", "imports": []})
                return super().complete_json(system, user, schema)

        llm = Terco()
        project = Path(tempfile.mkdtemp(prefix="bc_reimpl_")) / "proyecto"
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        result = Engine(domain, llm=llm).run({"contexto.texto": "Un sistema de cálculos sencillos con reglas de negocio."})
        self.assertEqual(llm.calls.count("reparar"), 4)  # 2 vueltas × 2 candidatas (ADR 0038)
        self.assertEqual(llm.calls.count("reimplementar"), 2)  # 1 reimplementación × 2 candidatas (ADR 0038)
        datos = llm.reimpl_inputs[0]
        self.assertIn("raise NotImplementedError", datos["reimplementar.stub"])  # ve el stub, no el código anterior
        self.assertNotIn("x * 4", json.dumps(datos))
        self.assertTrue(result.facts["pruebas.ok"])
        self.assertEqual(result.facts["cambio.objetivo"], "reimplementacion")



class FormulaEnPlanTest(unittest.TestCase):
    def setUp(self):
        self.tools = _dev_tools()

    def _plan(self, formula_total):
        return self.tools.validar_plan(None, "tienda", [{"nombre": "precios", "funciones": [
            {"nombre": "con_iva", "firma": "con_iva(precio: float) -> float", "descripcion": "x", "devuelve": "importe en euros", "formula": "round(precio * 1.21, 2)"},
            {"nombre": "total_linea", "firma": "total_linea(precio_unitario: float, cantidad: int) -> float", "descripcion": "x",
             "devuelve": "importe en euros", "formula": formula_total},
        ]}], [], "")

    def test_valid_formula_is_kept_and_reaches_the_stub(self):
        plan = self._plan("con_iva(precio_unitario * cantidad)")
        self.assertTrue(plan["ok"], plan["errores"])
        fn = plan["funciones"][1]
        self.assertEqual(fn["formula"], "con_iva(precio_unitario * cantidad)")
        self.assertIn("Fórmula: con_iva(precio_unitario * cantidad)", self.tools._stub(fn))

    def test_invalid_formulas_are_dropped_without_rejecting_the_plan(self):
        for formula, motivo in (("con_iva(precio * cantidad)", "['precio']"), ("math.ceil(cantidad)", "Attribute"), ("con_iva(", "no es una expresión")):
            with self.subTest(formula=formula):
                plan = self._plan(formula)
                self.assertTrue(plan["ok"], plan["errores"])
                self.assertEqual(plan["funciones"][1]["formula"], "")
                self.assertTrue(any(motivo in n for n in plan["normalizaciones"]), plan["normalizaciones"])

    def test_accented_function_names_in_formula_are_normalized(self):
        plan = self.tools.validar_plan(None, "tienda", [{"nombre": "precios", "funciones": [
            {"nombre": "con_iva", "firma": "con_iva(p: float) -> float", "descripcion": "x", "devuelve": "importe en euros"},
            {"nombre": "total_línea", "firma": "total_línea(p: float, n: int) -> float", "descripcion": "x", "devuelve": "importe en euros", "formula": "con_iva(p * n)"},
        ]}], [], "")
        self.assertEqual(plan["funciones"][1]["formula"], "con_iva(p * n)")


class FormulaFlechaTest(unittest.TestCase):
    def test_formula_in_example_format_keeps_the_expression(self):
        plan = _dev_tools().validar_plan(None, "tienda", [{"nombre": "precios", "funciones": [
            {"nombre": "con_iva", "firma": "con_iva(p: float) -> float", "descripcion": "x", "devuelve": "importe en euros",
             "formula": "con_iva(p) -> round(p * 1.21, 2)"},
            {"nombre": "total_línea", "firma": "total_línea(p: float, n: int) -> float", "descripcion": "x", "devuelve": "importe en euros",
             "formula": "total_línea(p, n) -> con_iva(p * n)"},
        ]}], [], "")
        self.assertTrue(plan["ok"], plan["errores"])
        self.assertEqual([f["formula"] for f in plan["funciones"]], ["round(p * 1.21, 2)", "con_iva(p * n)"])


class ProgresoConObjetivoTest(unittest.TestCase):
    def test_switching_target_counts_as_progress(self):
        d = json.loads((REPO / "domains" / "dev_python" / "cells" / "fase_correccion.json").read_text())
        self.assertIn("corregir.obligado", d["loop"]["progress"])

    def test_fix_reaches_the_test_after_reimplementation(self):
        """Implementación correcta + test mal: impl, impl, reimplementar y después test, sin atasco previo."""
        class TestMalo(FakeDevLLM):
            def complete_json(self, system, user, schema):
                if "tests unittest de UNA función" in system:
                    self.calls.append("test")
                    datos = datos_de(user)
                    esperado = {"doble": "doble(2), 5", "sumar": "sumar(1, 2), 3"}[datos["fn.nombre"]]  # doble: test mal
                    return json.dumps({"codigo": f"def test_{datos['fn.nombre']}(self):\n    self.assertEqual({esperado})\n", "imports": []})
                if "Implementa desde cero" in system:
                    self.calls.append("reimplementar")
                    return json.dumps({"codigo": "def doble(x: int) -> int:\n    return x * 2\n", "imports": []})
                if "Un test falla" in system:
                    self.calls.append("reparar")
                    datos = datos_de(user)
                    if datos.get("reparar.obligado") == "test":
                        return json.dumps({"objetivo": "test", "explicacion": "el test está mal", "codigo": "def test_doble(self):\n    self.assertEqual(doble(2), 4)\n", "imports": []})
                    return json.dumps({"objetivo": "implementacion", "explicacion": "parche", "codigo": "def doble(x: int) -> int:\n    return x + x\n", "imports": []})
                return super().complete_json(system, user, schema)

        llm = TestMalo()
        project = Path(tempfile.mkdtemp(prefix="bc_prog_")) / "proyecto"
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        result = Engine(domain, llm=llm).run({"contexto.texto": "Un sistema de cálculos sencillos con reglas de negocio."})
        self.assertIn("reimplementar", llm.calls)
        self.assertTrue(result.facts["pruebas.ok"], result.facts.get("pruebas.firma"))
        self.assertFalse(result.facts["fase_correccion.loop.atasco"])


class Peldano4Test(unittest.TestCase):
    def test_impossible_imports_are_caught_by_the_import_check(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_imp_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/m.py", "def f(x: float) -> float:\n    raise NotImplementedError\n")
        tools = _dev_tools()
        res = tools.implementar_funcion(ctx, "pkg/m.py", "f", "def f(x: float) -> float:\n    return round(x, 2)\n", imports=["from math import round"])
        self.assertFalse(res["ok"])
        self.assertIn("cannot import name 'round' from 'math'", res["error"])
        self.assertIn("raise NotImplementedError", ctx.read_text("pkg/m.py"))  # se restauró el fichero
        self.assertNotIn("from math import round", ctx.read_text("pkg/m.py"))  # también el import añadido

    def test_disappeared_tests_count_as_regression(self):
        from braincontext.codetools import compare_runs

        before = {"tests": ["t.a", "t.b", "u.c"], "fallos": [{"test": "t.b"}]}
        after = {"tests": ["t.b", "loader.u"], "fallos": [{"test": "t.b"}, {"test": "loader.u"}]}  # t.a y u.c ya no existen
        cmp = compare_runs(None, before, after)
        self.assertEqual(cmp["broken"], ["t.a", "u.c"])
        self.assertTrue(cmp["regression"])


class AislamientoDeTestsTest(unittest.TestCase):
    def test_tests_run_in_an_isolated_working_directory(self):
        from braincontext.codetools import run_tests, write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_aisl_")))
        write_file(ctx, "tienda.json", '["datos reales"]')
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_x.py", (
            "import unittest\n\n\nclass TestX(unittest.TestCase):\n"
            "    def test_escribe_ruta_relativa(self):\n"
            "        with open('tienda.json', 'w') as f:\n            f.write('[]')\n"
            "        self.assertTrue(True)\n"
        ))
        res = run_tests(ctx)
        self.assertTrue(res["ok"], res)
        self.assertEqual(ctx.read_text("tienda.json"), '["datos reales"]\n')  # los datos del proyecto no se tocan


class ErroresDeSintaxisTest(unittest.TestCase):
    def test_syntax_errors_show_the_failing_line(self):
        tools = _dev_tools()
        _, _, err = tools._normalize_code("def test_a(self):\n    self.assertEqual(x, '[\n    1]')\n")
        self.assertIn("`self.assertEqual(x, '[`", err)


class NucleoYBordesTest(unittest.TestCase):
    """ADR 0030: funciones de calculo (núcleo puro) y de entrada_salida (bordes)."""

    def setUp(self):
        self.tools = _dev_tools()

    def _plan(self, **fn):
        base = {"nombre": "guardar", "firma": "guardar(ruta: str, datos: list) -> None", "descripcion": "x",
                "devuelve": "", "ejemplos": ["guardar y cargar devuelve lo mismo"]}
        base.update(fn)
        return self.tools.validar_plan(None, paquete="tienda", modulos=[{"nombre": "almacen", "funciones": [base]}])

    def test_io_function_needs_effect_but_not_a_return_value(self):
        sin_efecto = self._plan(tipo="entrada_salida")
        self.assertIn("falta 'efecto'", sin_efecto["errores"][0])
        ok = self._plan(tipo="entrada_salida", efecto="escribe los datos como JSON en el fichero ruta", formula="json.dump(datos)")
        self.assertTrue(ok["ok"], ok["errores"])
        fn = ok["funciones"][0]
        self.assertEqual((fn["tipo"], fn["devuelve"], fn["formula"]), ("entrada_salida", "nada (None)", ""))
        self.assertEqual(fn["efecto"], "escribe los datos como JSON en el fichero ruta")

    def test_type_is_inferred_from_effect_and_calculation_keeps_return_contract(self):
        self.assertEqual(self._plan(efecto="escribe los datos en el fichero ruta")["funciones"][0]["tipo"], "entrada_salida")
        calculo = self._plan(tipo="cálculo")
        self.assertIn("falta 'devuelve'", calculo["errores"][0])  # el contrato de retorno se mantiene en el núcleo
        ok = self._plan(tipo="calculo", firma="total(xs: list) -> float", nombre="total", devuelve="total en euros", efecto="ninguno")
        self.assertTrue(ok["ok"], ok["errores"])
        self.assertEqual(ok["funciones"][0]["efecto"], "")

    def test_engine_decides_the_type_from_the_declared_effect(self):
        # el modelo etiquetó la CLI como 'calculo' pero describió su efecto (peldaño 8)
        res = self._plan(tipo="calculo", nombre="ejecutar", firma="ejecutar(argv: list[str]) -> int",
                         devuelve="código de salida (0 o 1)", efecto="Escribe mensajes de salida según la orden")
        self.assertTrue(res["ok"], res["errores"])
        self.assertEqual(res["funciones"][0]["tipo"], "entrada_salida")
        self.assertTrue(any("'calculo' → 'entrada_salida'" in n for n in res["normalizaciones"]))
        nada = self._plan(tipo="calculo", nombre="total", firma="total(xs: list) -> float", devuelve="total en euros", efecto="nada (None)")
        self.assertEqual((nada["funciones"][0]["tipo"], nada["funciones"][0]["efecto"]), ("calculo", ""))

    def test_io_function_returning_a_status_code_needs_no_units(self):
        ok = self._plan(tipo="entrada_salida", nombre="main", firma="main(argv: list[str]) -> int",
                        devuelve="código de salida (0 si va bien, 1 si hay error)", efecto="escribe mensajes por la salida estándar")
        self.assertTrue(ok["ok"], ok["errores"])
        calculo = self._plan(tipo="calculo", nombre="total", firma="total(xs: list) -> float", devuelve="el total calculado")
        self.assertIn("no indica la unidad", calculo["errores"][0])  # en el núcleo, la unidad sigue siendo obligatoria

    def test_stub_documents_the_effect(self):
        fn = self._plan(tipo="entrada_salida", efecto="escribe los datos como JSON en el fichero ruta")["funciones"][0]
        self.assertIn("Efecto: escribe los datos como JSON", self.tools._stub(fn))

    def test_llm_tests_keep_standard_library_imports_in_the_header(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_io_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/almacen.py", "import json\n\n\ndef guardar(ruta, datos):\n    with open(ruta, 'w') as f:\n        json.dump(datos, f)\n")
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_almacen.py", "import unittest\n\nfrom pkg.almacen import guardar\n\n\nclass TestAlmacen(unittest.TestCase):\n    pass\n")
        codigo = (
            "import os\nimport tempfile\nimport json\nfrom pkg.almacen import guardar\n\n"
            "def test_guardar_escribe_json(self):\n"
            "    with tempfile.TemporaryDirectory() as tmp:\n"
            "        ruta = os.path.join(tmp, 'd.json')\n"
            "        guardar(ruta, [1])\n"
            "        with open(ruta) as f:\n"
            "            self.assertEqual(json.load(f), [1])\n"
        )
        res = self.tools.insertar_test(ctx, "tests/test_almacen.py", "TestAlmacen", "guardar", codigo)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["imports"], ["import os", "import tempfile", "import json"])
        texto = ctx.read_text("tests/test_almacen.py")
        self.assertLess(texto.index("import tempfile"), texto.index("class TestAlmacen"))
        self.assertEqual(texto.count("from pkg.almacen import guardar"), 1)  # el del plan no se duplica

    def test_rejected_test_does_not_leave_its_imports(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_io2_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/m.py", "def f(x):\n    return x\n")
        write_file(ctx, "tests/__init__.py", "")
        previo = "import unittest\n\nfrom pkg.m import f\n\n\nclass TestM(unittest.TestCase):\n    pass\n"
        write_file(ctx, "tests/test_m.py", previo)
        codigo = "import os\n\ndef test_f(self):\n    self.assertEqual(f(os.sep), no_existe)\n"  # F821: no_existe
        res = self.tools.insertar_test(ctx, "tests/test_m.py", "TestM", "f", codigo)
        self.assertFalse(res["ok"])
        self.assertIn("F821", res["error"])
        self.assertEqual(ctx.read_text("tests/test_m.py"), previo)


class FuncionesSinTestsTest(unittest.TestCase):
    def test_function_without_tests_is_reported_not_hidden(self):
        class SinTestsDoble(FakeDevLLM):
            def complete_json(self, system, user, schema):
                datos = datos_de(user)
                if "tests unittest de UNA función" in system and datos["fn.nombre"] == "doble":
                    self.calls.append("test")
                    return json.dumps({"codigo": "class X:\n\ndef test_doble(self):\n    pass\n", "imports": []})  # no compila
                return super().complete_json(system, user, schema)

        project = Path(tempfile.mkdtemp(prefix="bc_sintests_")) / "proyecto"
        domain = load_domain(REPO / "domains" / "dev_python", project_root=project)
        result = Engine(domain, llm=SinTestsDoble()).run({"contexto.texto": "Un sistema de cálculos sencillos con reglas de negocio."})
        self.assertEqual(result.facts["tests.sin_tests"], ["doble"])
        self.assertEqual(result.facts["tests.escritos"], 1)
        self.assertIn("SIN TESTS: ['doble']", result.report())


class ModuloDeTestsEstandarTest(unittest.TestCase):
    def test_standard_test_module_is_accepted(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_mod_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/m.py", "def doble(x):\n    return x * 2\n")
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_m.py", "import unittest\n\nfrom pkg.m import doble\n\n\nclass TestM(unittest.TestCase):\n    pass\n")
        modulo = ("import unittest\nimport math\n\nclass TestDoble(unittest.TestCase):\n    def test_doble(self):\n"
                  "        self.assertEqual(doble(2), math.floor(4.2))\n\nif __name__ == '__main__':\n    unittest.main()\n")
        res = _dev_tools().insertar_test(ctx, "tests/test_m.py", "TestM", "doble", modulo)
        self.assertTrue(res["ok"], res)
        texto = ctx.read_text("tests/test_m.py")
        self.assertEqual(texto.count("__main__"), 0)  # el fichero de prueba no tenía main y no se añade
        self.assertIn("import math", texto)


class LlamadaComoAtributoTest(unittest.TestCase):
    def test_attribute_call_gets_the_standard_ruff_error(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_attr_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/m.py", "def doble(x):\n    return x * 2\n")
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_m.py", "import unittest\n\nfrom pkg.m import doble\n\n\nclass TestM(unittest.TestCase):\n    pass\n")
        res = _dev_tools().insertar_test(ctx, "tests/test_m.py", "TestM", "doble", "def test_doble(self):\n    self.assertEqual(fn.doble(2), 4)\n")
        self.assertFalse(res["ok"])
        self.assertIn("F821", res["error"])
        self.assertIn("fn", res["error"])


class FormulasVerificadasTest(unittest.TestCase):
    """ADR 0032: la fórmula que contradice sus ejemplos se descarta (los ejemplos del contexto mandan)."""

    def _plan(self, formula_linea):
        return _dev_tools().validar_plan(None, paquete="tienda", modulos=[
            {"nombre": "impuestos", "funciones": [
                {"nombre": "precio_con_iva", "tipo": "calculo", "firma": "precio_con_iva(precio: float) -> float",
                 "descripcion": "x", "devuelve": "precio con IVA en euros", "formula": "round(precio * 1.21, 2)",
                 "ejemplos": ["precio_con_iva(100) -> 121.0", "precio_con_iva(-1) -> ValueError"]}]},
            {"nombre": "pedidos", "funciones": [
                {"nombre": "total_linea", "tipo": "calculo", "firma": "total_linea(precio: float, cantidad: int) -> float",
                 "descripcion": "x", "devuelve": "total de la línea en euros", "formula": formula_linea,
                 "ejemplos": ["total_linea(10, 3) -> 36.3", "total_linea(2.50, 4) -> 12.1"]}]},
        ])

    def test_formula_that_contradicts_its_example_is_rejected(self):
        res = self._plan("round(precio_con_iva(precio) * cantidad, 2)")  # IVA por unidad: 2.50 × 4 da 12.08
        self.assertTrue(res["ok"], res["errores"])  # no se bloquea el plan: la fórmula se descarta
        linea = next(f for f in res["funciones"] if f["nombre"] == "total_linea")
        self.assertEqual(linea["formula"], "")
        self.assertTrue(any("da 12.08 para total_linea(2.5, 4), pero su ejemplo dice 12.1" in n for n in res["normalizaciones"]))

    def test_coherent_formula_is_accepted(self):
        res = self._plan("precio_con_iva(precio * cantidad)")
        self.assertTrue(res["ok"], res["errores"])

    def test_examples_that_cannot_be_evaluated_never_reject(self):
        tools = _dev_tools()
        fns = [{"nombre": "f", "modulo": "m", "tipo": "calculo", "firma": "f(x: float) -> float", "formula": "g(x) * 2",
                "ejemplos": ["f(1) -> 99", "f(-1) -> ValueError"]},
               {"nombre": "g", "modulo": "m", "tipo": "calculo", "firma": "g(x: float) -> float", "formula": "",
                "ejemplos": []}]
        self.assertEqual(tools._verificar_formulas(fns), [])  # g no tiene fórmula: f no es verificable


class EscenariosTest(unittest.TestCase):
    """ADR 0033/0034: en una CLI, los escenarios del contexto son pasos (orden, salida, código) copiados del contexto,
    convertidos por el motor en tests de aceptación protegidos."""

    CONTEXTO = ("Un día normal: el dependiente escribe `valor` y ve `Valor del almacén: 0.0 €`. Da de alta una mesa con "
                "`alta A1 Mesa 50 3` y ve `Producto A1 dado de alta`. Si repite `alta A1 Mesa 50 3`, ve "
                "`Error: no se pudo dar de alta A1` y la orden devuelve 1.")
    FUNCIONES = [{"nombre": "main", "modulo": "cli", "firma": "main(argv: list[str]) -> int", "archivo": "pkg/cli.py"}]

    def setUp(self):
        self.tools = _dev_tools()

    def _validar(self, pasos):
        return self.tools.validar_escenarios(None, [{"nombre": "día normal", "pasos": pasos}], self.FUNCIONES, self.CONTEXTO)

    def test_valid_translation_builds_main_calls(self):
        res = self._validar([{"orden": "valor", "salida": "Valor del almacén: 0.0 €", "codigo_salida": ""},
                             {"orden": "alta A1 Mesa 50 3", "salida": "`Error: no se pudo dar de alta A1`", "codigo_salida": "1"}])
        self.assertTrue(res["ok"], res["error"])
        pasos = res["escenarios"][0]["pasos"]
        self.assertEqual(pasos[0]["llamada"], "main(['valor'])")
        self.assertEqual((pasos[1]["llamada"], pasos[1]["resultado"]), ("main(['alta', 'A1', 'Mesa', '50', '3'])", 1))

    def test_invented_values_are_rejected(self):
        casos = [
            ({"orden": "alta B9 Silla 5 1", "salida": "Producto B9 dado de alta"}, "la orden 'alta B9 Silla 5 1' no aparece"),
            ({"orden": "valor", "salida": "Valor del almacén: 99.0 €"}, "no aparece tal cual en el contexto"),
            ({"orden": "valor", "codigo_salida": "7"}, "el código de salida 7 no aparece"),
            ({"orden": "valor", "codigo_salida": "uno"}, "debe ser un número entero"),
            ({"orden": "valor"}, "no comprueba nada"),
            ({"orden": "", "salida": "Producto A1 dado de alta"}, "falta la orden"),
        ]
        for paso, mensaje in casos:
            with self.subTest(paso=paso):
                res = self._validar([paso])
                self.assertFalse(res["ok"])
                self.assertIn(mensaje, res["error"])

    def _proyecto(self, main_ok):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_esc_")))
        write_file(ctx, "pkg/__init__.py", "")
        valor = "0.0" if main_ok else "1.0"
        write_file(ctx, "pkg/cli.py", f"def main(argv):\n    if argv == ['valor']:\n        print('Valor del almacén: {valor} €')\n        return 0\n    return 1\n")
        write_file(ctx, "tests/__init__.py", "")
        validado = self._validar([{"orden": "valor", "salida": "Valor del almacén: 0.0 €", "codigo_salida": ""}])
        res = self.tools.generar_tests_escenarios(ctx, validado["escenarios"], self.FUNCIONES)
        self.assertTrue(res["ok"], res)
        return ctx

    def test_generated_acceptance_tests_detect_a_wrong_program(self):
        from braincontext.codetools import run_tests

        self.assertTrue(run_tests(self._proyecto(main_ok=True))["ok"])
        mal = run_tests(self._proyecto(main_ok=False))
        self.assertFalse(mal["ok"])
        self.assertIn("test_escenario_1", mal["fallos"][0]["test"])
        self.assertIn("la orden 'valor' debía escribir 'Valor del almacén: 0.0 €' y escribió 'Valor del almacén: 1.0 €'", mal["fallos"][0]["mensaje"])
        self.assertIn("difieren en: '0' → '1'", mal["fallos"][0]["mensaje"])

    def test_failure_shows_what_the_program_wrote_before_the_exit_code(self):
        from braincontext.codetools import run_tests, write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_esc2_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/cli.py", "def main(argv):\n    if len(argv) < 2:\n        print('Error: orden inválida')\n        return 1\n    return 0\n")
        write_file(ctx, "tests/__init__.py", "")
        validado = self._validar([{"orden": "valor", "salida": "Valor del almacén: 0.0 €", "codigo_salida": ""}])
        self.tools.generar_tests_escenarios(ctx, validado["escenarios"], self.FUNCIONES)
        mensaje = run_tests(ctx)["fallos"][0]["mensaje"]
        self.assertIn("debía escribir 'Valor del almacén: 0.0 €' y escribió 'Error: orden inválida'", mensaje)

    def test_cli_main_tests_come_only_from_scenarios(self):
        from braincontext import Engine

        domain = load_domain(REPO / "domains" / "dev_python", project_root=Path(tempfile.mkdtemp(prefix="bc_main_")))
        res = Engine(domain, llm=None).run({"fn": {"nombre": "main", "modulo": "cli"}, "plan": {"arquetipo": "cli"}, "tests.escritos": 0}, entry="test_funcion")
        self.assertEqual(res.facts["tests.escritos"], 1)  # cuenta como probada por los escenarios, sin llamar al modelo
        self.assertIn("tests_main_escenarios", [e["cell"] for e in res.trace if e.get("kind") == "fire"])

    def test_scenario_tests_are_protected(self):
        self.assertTrue(self.tools._TEST_DEL_PLAN.search("test_escenario_3"))
        descartados = ["implementacion en f no arregló tests.test_escenarios.TestEscenarios.test_escenario_1 (siguió fallando)"] * 2
        descartados.append("reimplementacion en f no arregló tests.test_escenarios.TestEscenarios.test_escenario_1 (siguió fallando)")
        self.assertEqual(self.tools.objetivo_obligado(None, descartados, "tests.test_escenarios.TestEscenarios.test_escenario_1"), "implementacion")


class ArquetipoCliTest(unittest.TestCase):
    """ADR 0034: en una CLI, la interfaz main(argv: list[str]) -> int la fija el motor."""

    def _plan(self, funciones_cli, arquetipo="cli", limite=None):
        modulos = [{"nombre": "inventario", "funciones": [
            {"nombre": "valor", "tipo": "calculo", "firma": "valor(inv: list) -> float", "descripcion": "x", "devuelve": "valor en euros", "ejemplos": []}]}]
        if funciones_cli is not None:
            modulos.append({"nombre": "cli", "funciones": funciones_cli})
        return _dev_tools().validar_plan(None, paquete="tienda", modulos=modulos, arquetipo=arquetipo, max_funciones=limite)

    def test_the_only_cli_function_becomes_main(self):
        res = self._plan([{"nombre": "ejecutar_orden", "tipo": "calculo", "firma": "ejecutar_orden(orden: str, args: list[str]) -> int",
                           "descripcion": "Interpreta la orden", "devuelve": "código (0 o 1)", "efecto": "nada (None)"}])
        self.assertTrue(res["ok"], res["errores"])
        main = next(f for f in res["funciones"] if f["modulo"] == "cli")
        self.assertEqual((main["nombre"], main["firma"], main["tipo"]), ("main", "main(argv: list[str]) -> int", "entrada_salida"))
        self.assertTrue(main["descripcion"].startswith("Interpreta la orden"))  # lo que describe el modelo se conserva
        self.assertIn("argv[0] es la orden", main["descripcion"])  # y el arquetipo fija el contrato de argv
        self.assertEqual(res["arquetipo"], "cli")

    def test_missing_cli_module_is_added_without_counting_against_the_limit(self):
        res = self._plan(None, limite=1)
        self.assertTrue(res["ok"], res["errores"])
        self.assertIn("main", [f["nombre"] for f in res["funciones"]])

    def test_main_in_another_module_is_moved_to_cli(self):
        tools = _dev_tools()
        res = tools.validar_plan(None, paquete="tienda", arquetipo="cli", modulos=[
            {"nombre": "inventario", "funciones": [{"nombre": "valor", "tipo": "calculo", "firma": "valor(inv: list) -> float",
                                                   "descripcion": "x", "devuelve": "valor en euros", "ejemplos": []}]},
            {"nombre": "main", "funciones": [{"nombre": "main", "firma": "main(args) -> int", "descripcion": "Interpreta órdenes",
                                             "devuelve": "código", "efecto": "escribe mensajes"}]}])
        self.assertTrue(res["ok"], res["errores"])
        self.assertEqual(sorted(res["modulos"]), ["cli", "inventario"])
        self.assertEqual([f["modulo"] for f in res["funciones"] if f["nombre"] == "main"], ["cli"])

    def test_library_plans_are_untouched(self):
        res = self._plan(None, arquetipo="biblioteca")
        self.assertEqual([f["nombre"] for f in res["funciones"]], ["valor"])
        self.assertEqual(res["arquetipo"], "biblioteca")


class ImportsYAceptacionTest(unittest.TestCase):
    """ADR 0034 (imports del plan los decide el motor) y ADR 0033 (la implementación ve sus tests de aceptación)."""

    PLAN = [
        {"nombre": "cargar_inventario", "modulo": "almacen", "archivo": "tienda/almacen.py", "firma": "cargar_inventario(ruta: str) -> list"},
        {"nombre": "valor", "modulo": "inventario", "archivo": "tienda/inventario.py", "firma": "valor(inv: list) -> float"},
        {"nombre": "main", "modulo": "cli", "archivo": "tienda/cli.py", "firma": "main(argv: list[str]) -> int",
         "test_archivo": "tests/test_cli.py", "test_clase": "TestCli"},
    ]

    def test_plan_imports_from_the_wrong_module_are_replaced(self):
        tools = _dev_tools()
        codigo = ("import json\nfrom tienda.inventario import valor, cargar_inventario\n\ndef main(argv):\n"
                  "    from tienda.inventario import cargar_inventario, valor\n    import os\n"
                  "    print(valor(cargar_inventario('tienda.json')), json, os)\n    return 0\n")
        err, source, imports = tools._check_function(codigo, "main", ["argv"], tools._plan_por_nombre(self.PLAN), "tienda/cli.py")
        self.assertIsNone(err)
        self.assertNotIn("from tienda.inventario import cargar_inventario", source + "".join(imports))
        self.assertIn("import os", source)  # lo que no es del plan se conserva
        self.assertIn("import json", imports)
        self.assertIn("from tienda.almacen import cargar_inventario", imports)  # el correcto, del plan
        self.assertIn("from tienda.inventario import valor", imports)

    def test_implementation_sees_the_acceptance_tests_of_its_function(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_acc_")))
        write_file(ctx, "tienda/__init__.py", "")
        write_file(ctx, "tienda/cli.py", 'def main(argv: list[str]) -> int:\n    """Interpreta la orden."""\n    raise NotImplementedError\n')
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_cli.py", "import unittest\n\nfrom tienda.cli import main\n\n\nclass TestCli(unittest.TestCase):\n    pass\n")
        write_file(ctx, "tests/test_escenarios.py", (
            "import unittest\n\nfrom tienda.cli import main\n\n\nclass TestEscenarios(unittest.TestCase):\n"
            "    def test_escenario_1(self):\n        self.assertEqual(main(['valor']), 0)\n"))
        info = _dev_tools().contexto_funcion(ctx, self.PLAN[2], self.PLAN)
        self.assertTrue(any("main(['valor'])" in t for t in info["tests"]), info["tests"])


class EdicionesTest(unittest.TestCase):
    """ADR 0035: las correcciones son ediciones BUSCAR/REEMPLAZAR; el objetivo lo decide el motor cuando lo sabe."""

    FUNCION = ("def main(argv):\n    if argv[0] == 'alta':\n        if existe:\n"
               "            print(f'Error: el código {argv[1]} ya existe')\n            return 1\n    return 0\n")

    def setUp(self):
        self.tools = _dev_tools()

    def _edicion(self, buscar, reemplazar):
        return f"<<<<<<< BUSCAR\n{buscar}\n=======\n{reemplazar}\n>>>>>>> REEMPLAZAR\n"

    def test_exact_and_reindented_edits(self):
        exacta = self._edicion("            print(f'Error: el código {argv[1]} ya existe')", "            print(f'Error: no se pudo dar de alta {argv[1]}')")
        nuevo, err = self.tools.aplicar_ediciones(self.FUNCION, exacta)
        self.assertIsNone(err)
        self.assertIn("print(f'Error: no se pudo dar de alta {argv[1]}')", nuevo)
        sin_sangria = self._edicion("print(f'Error: el código {argv[1]} ya existe')\nreturn 1", "print('X')\nreturn 1")
        nuevo, err = self.tools.aplicar_ediciones(self.FUNCION, sin_sangria)
        self.assertIsNone(err)
        self.assertIn("            print('X')\n            return 1", nuevo)  # se re-sangra como el original

    def test_missing_or_ambiguous_search_is_a_precise_error(self):
        _, err = self.tools.aplicar_ediciones(self.FUNCION, self._edicion("print('no existe')", "x"))
        self.assertIn("no aparece en el bloque", err)
        _, err = self.tools.aplicar_ediciones("if x:\n    a = 1\nelse:\n    a = 1\n", self._edicion("    a = 1", "    a = 2"))
        self.assertIn("aparece 2 veces (línea 2, después de `if x:`; línea 4, después de `else:`)", err)
        _, err = self.tools.aplicar_ediciones(self.FUNCION, "print('sin marcas')")
        self.assertIn("no hay ninguna edición completa", err)

    def test_protected_test_forces_implementation_from_the_first_attempt(self):
        t = "tests.test_escenarios.TestEscenarios.test_escenario_1"
        self.assertEqual(self.tools.objetivo_obligado(None, [], t), "implementacion")

    def test_edit_goes_to_the_forced_target_even_if_the_model_says_test(self):
        from braincontext.codetools import read_block, write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_edit_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/cli.py", self.FUNCION.replace("if existe:", "if True:"))
        bloque = read_block(ctx, "pkg/cli.py", "main")
        info = {"ok": True, "test": "tests.test_escenarios.TestEscenarios.test_escenario_1", "impl_archivo": "pkg/cli.py",
                "impl_bloque": "main", "impl_codigo": bloque["content"], "impl_hash": bloque["hash"]}
        edicion = self._edicion("            print(f'Error: el código {argv[1]} ya existe')", "            print(f'Error: no se pudo dar de alta {argv[1]}')")
        res = self.tools.aplicar_correccion(ctx, info, "test", edicion, funciones=[], obligado="implementacion")
        self.assertTrue(res["ok"], res)
        self.assertIn("no se pudo dar de alta", ctx.read_text("pkg/cli.py"))
        self.assertTrue(any("fijado por el motor" in n for n in res["normalizaciones"]))


class SeccionDelContextoTest(unittest.TestCase):
    """ADR 0040: cada función recibe la parte del contexto del usuario que la describe."""

    CONTEXTO = ("# Tienda\n\nIntro.\n\n## Módulo `cli`\n\n### La función `main(argv)`\n\n- `valor`: escribe `Valor: 1.00 €`.\n"
                "- Cualquier otra orden: escribe `Orden no válida`.\n\n## Un día normal\n\n1. Escribe `valor`.\n")

    def test_sections_and_their_text(self):
        tools = _dev_tools()
        self.assertEqual(tools.secciones_contexto(None, self.CONTEXTO)["titulos"],
                         ["Tienda", "Módulo `cli`", "La función `main(argv)`", "Un día normal"])
        texto = tools.seccion_del_contexto(self.CONTEXTO, "Módulo `cli`")
        self.assertIn("Orden no válida", texto)  # incluye sus subsecciones
        self.assertNotIn("Un día normal", texto)  # y se corta en la siguiente sección del mismo nivel

    def test_plan_stores_the_specification_of_each_function(self):
        res = _dev_tools().validar_plan(None, paquete="tienda", contexto=self.CONTEXTO, modulos=[{"nombre": "inventario", "funciones": [
            {"nombre": "valor", "tipo": "calculo", "firma": "valor(inv: list) -> float", "descripcion": "x",
             "devuelve": "valor en euros", "ejemplos": [], "seccion": "La función `main(argv)`"}]}])
        self.assertTrue(res["ok"], res["errores"])
        self.assertIn("Orden no válida", res["funciones"][0]["especificacion"])


class DespachadorCliTest(unittest.TestCase):
    """ADR 0036: en una CLI, main la genera el motor y el modelo implementa una función por orden."""

    CONTEXTO = "Órdenes: `alta` y `valor`. Cualquier otra orden: escribe `Orden no válida` y devuelve 1."

    def _plan(self):
        return _dev_tools().validar_plan(None, paquete="tienda", arquetipo="cli", contexto=self.CONTEXTO, mensaje_orden_no_valida="Orden no válida",
                                         modulos=[{"nombre": "cli", "funciones": [
                                             {"nombre": "orden_alta", "firma": "orden_alta(a, b)", "descripcion": "Da de alta", "devuelve": "código", "efecto": "guarda"},
                                             {"nombre": "orden_valor", "firma": "orden_valor()", "descripcion": "Escribe el valor", "devuelve": "código", "efecto": "escribe"}]}])

    def test_plan_has_command_functions_and_a_generated_main(self):
        res = self._plan()
        self.assertTrue(res["ok"], res["errores"])
        por_nombre = {f["nombre"]: f for f in res["funciones"]}
        self.assertEqual(por_nombre["orden_alta"]["firma"], "orden_alta(args: list[str]) -> int")
        self.assertTrue(por_nombre["main"]["generada"])
        self.assertEqual(res["mensaje_orden_no_valida"], "Orden no válida")

    def test_generated_dispatcher_delegates_and_rejects_unknown_commands(self):
        import subprocess
        import sys

        from braincontext.tools import ToolContext

        raiz = Path(tempfile.mkdtemp(prefix="bc_desp_"))
        ctx = ToolContext(raiz)
        tools = _dev_tools()
        res = tools.crear_estructura(ctx, self._plan())
        self.assertTrue(res["ok"], res)
        cli = ctx.read_text("tienda/cli.py")
        cli = cli.replace("def orden_valor(args: list[str]) -> int:", "def orden_valor(args: list[str]) -> int:\n    print('valor', args)\n    return 0\n\ndef _x():")
        ctx.safe_path("tienda/cli.py").write_text(cli, encoding="utf-8")
        prog = "import sys; from tienda.cli import main; c = main(sys.argv[1:]); print('codigo', c)"
        ok = subprocess.run([sys.executable, "-c", prog, "valor", "x"], cwd=raiz, capture_output=True, text=True)
        self.assertIn("valor ['x']", ok.stdout)
        self.assertIn("codigo 0", ok.stdout)
        mal = subprocess.run([sys.executable, "-c", prog, "vender", "A1"], cwd=raiz, capture_output=True, text=True)
        self.assertIn("Orden no válida", mal.stdout)
        self.assertIn("codigo 1", mal.stdout)

    def test_failures_in_the_dispatcher_go_to_the_command_function(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_desp2_")))
        tools = _dev_tools()
        plan = self._plan()
        tools.crear_estructura(ctx, plan)
        write_file(ctx, "tests/test_escenarios.py", "import unittest\n\nfrom tienda.cli import main\n\n\nclass TestEscenarios(unittest.TestCase):\n"
                   "    def test_escenario_1(self):\n        self.assertEqual(main(['valor']), 0)\n", overwrite=True)
        fallo = {"test": "tests.test_escenarios.TestEscenarios.test_escenario_1", "mensaje": "AssertionError: [orden_valor] valor: …",
                 "test_archivo": "tests/test_escenarios.py", "test_bloque": "TestEscenarios.test_escenario_1", "traza": []}
        info = tools.contexto_fallo(ctx, fallo, plan["funciones"])
        self.assertEqual(info["impl_bloque"], "orden_valor")


class PoliticaIteracionTest(unittest.TestCase):
    """ADR 0037: primero lo protegido, presupuesto por test y cuarentena."""

    ESC = "tests.test_escenarios.TestEscenarios.test_escenario_1"
    LLM = "tests.test_almacen.TestAlmacen.test_cargar"

    def setUp(self):
        self.tools = _dev_tools()

    def test_attempts_are_counted_and_repeated_rejections_count_double(self):
        i = self.tools.registrar_intento(None, {}, {"ok": False, "error": "no compila", "test": self.LLM, "vuelta": 1})
        i = self.tools.registrar_intento(None, i, {"ok": False, "error": "no compila", "test": self.LLM, "vuelta": 1})  # misma vuelta: no
        self.assertEqual(i[self.LLM], 1)
        i = self.tools.registrar_intento(None, i, {"ok": False, "error": "no compila", "test": self.LLM, "vuelta": 2})  # mismo motivo: doble
        self.assertEqual(i[self.LLM], 3)

    def test_protected_first_and_quarantine_for_model_tests(self):
        pruebas = {"fallos": [{"test": self.LLM, "mensaje": "x"}, {"test": self.ESC, "mensaje": "y"}]}
        self.assertEqual(self.tools.elegir_fallo(None, pruebas, [], [])["test"], self.ESC)  # el escenario va primero
        solo_llm = {"fallos": [{"test": self.LLM, "mensaje": "x"}]}
        self.assertEqual(self.tools.tests_en_cuarentena(None, solo_llm, {self.LLM: 5}), [self.LLM])
        self.assertIsNone(self.tools.elegir_fallo(None, solo_llm, [], [], {self.LLM: 5}))
        self.assertEqual(self.tools.tests_en_cuarentena(None, {"fallos": [{"test": self.ESC}]}, {self.ESC: 9}), [])  # nunca lo protegido


class CandidatosTest(unittest.TestCase):
    def test_tests_choose_the_best_implementation(self):
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_cand_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/m.py", "def doble(x: int) -> int:\n    raise NotImplementedError\n")
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_m.py", "import unittest\n\nfrom pkg.m import doble\n\n\nclass TestM(unittest.TestCase):\n"
                   "    def test_doble(self):\n        self.assertEqual(doble(2), 4)\n")
        candidatos = [{"codigo": "def doble(x: int) -> int:\n    return x + 1\n"}, {"codigo": "def doble(x: int) -> int:\n    return x * 2\n"}]
        res = _dev_tools().implementar_mejor(ctx, "pkg/m.py", "doble", candidatos=candidatos, funciones=[])
        self.assertTrue(res["ok"], res)
        self.assertEqual((res["elegido"], res["tests_en_verde"]), (2, 1))
        self.assertIn("return x * 2", ctx.read_text("pkg/m.py"))


class TamanoFuncionTest(unittest.TestCase):
    def test_long_functions_are_rejected(self):
        tools = _dev_tools()
        larga = "def f(x):\n    \"\"\"Doc.\"\"\"\n" + "".join(f"    x = x + {i}\n" for i in range(45)) + "    return x\n"
        err, _, _ = tools._check_function(larga, "f", ["x"])
        self.assertIn("46 líneas de código (máximo 40)", err)
        corta = "def f(x):\n    \"\"\"Doc.\"\"\"\n    return x\n"
        self.assertIsNone(tools._check_function(corta, "f", ["x"])[0])



class ExtraerFuncionTest(unittest.TestCase):
    """ADR 0041: del módulo que devuelve el modelo se queda la función pedida (casos reales de las trazas)."""

    PLAN = {"cargar": {"nombre": "cargar", "modulo": "almacen", "archivo": "tienda/almacen.py"},
            "total": {"nombre": "total", "modulo": "inventario", "archivo": "tienda/inventario.py"}}

    def test_tests_main_guard_and_plan_copies_are_discarded(self):
        tools = _dev_tools()
        modulo = ("import json\nimport unittest\n\ndef total(inv):\n    \"\"\"Doc.\"\"\"\n    return sum(p['precio'] for p in inv)\n\n"
                  "def cargar(ruta):\n    return []\n\nclass TestTotal(unittest.TestCase):\n    def test_t(self):\n        self.assertEqual(total([]), 0)\n\n"
                  "if __name__ == '__main__':\n    unittest.main()\n")
        notas = []
        err, source, _ = tools._check_function(modulo, "total", ["inv"], self.PLAN, "tienda/inventario.py", notas)
        self.assertIsNone(err)
        self.assertNotIn("class TestTotal", source)
        self.assertEqual(len(notas), 3)  # clase de test, main y copia de cargar

    def test_new_helpers_are_nested_inside_the_function(self):
        tools = _dev_tools()
        codigo = "def _fmt(x):\n    return f'{x:.2f}'\n\ndef total(inv):\n    \"\"\"Doc.\"\"\"\n    return _fmt(sum(inv))\n"
        notas = []
        err, source, _ = tools._check_function(codigo, "total", ["inv"], self.PLAN, "tienda/inventario.py", notas)
        self.assertIsNone(err)
        self.assertTrue(source.startswith("def total(inv):"))
        self.assertIn("    def _fmt(x):", source)
        ns = {}
        exec(textwrap.dedent(source), ns)
        self.assertEqual(ns["total"]([1, 2]), "3.00")
        self.assertIn("función auxiliar _fmt definida dentro de total", notas)


class ObjetivoPorContenidoTest(unittest.TestCase):
    """ADR 0041: el objetivo de una corrección se decide por el contenido (caso real del peldaño 8, r3)."""

    def test_full_function_without_label_goes_to_the_implementation(self):
        from braincontext.codetools import read_block, write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_obj_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/cli.py", "def main(argv):\n    print('0.0')\n    return 0\n")
        b = read_block(ctx, "pkg/cli.py", "main")
        info = {"ok": True, "test": "tests.test_escenarios.TestEscenarios.test_escenario_1", "impl_archivo": "pkg/cli.py", "impl_bloque": "main",
                "impl_codigo": b["content"], "impl_hash": b["hash"], "test_bloque": "TestEscenarios.test_escenario_1"}
        res = _dev_tools().aplicar_correccion(ctx, info, None, "def main(argv):\n    print('0.00')\n    return 0\n", funciones=[], obligado="implementacion")
        self.assertTrue(res["ok"], res)  # sin línea 'objetivo:', pero el bloque define main: es la implementación
        self.assertIn("0.00", ctx.read_text("pkg/cli.py"))

    def test_edits_go_where_their_search_text_is(self):
        tools = _dev_tools()
        info = {"impl_codigo": "def f():\n    return 1\n", "test_codigo": "def test_f(self):\n    self.assertEqual(f(), 2)\n"}
        edicion = "<<<<<<< BUSCAR\n    self.assertEqual(f(), 2)\n=======\n    self.assertEqual(f(), 1)\n>>>>>>> REEMPLAZAR\n"
        self.assertEqual(tools._objetivo_por_contenido(info, edicion), "test")


class NombresConTildesTest(unittest.TestCase):
    def test_plan_names_written_with_accents_are_translated(self):
        """ADR 0041, caso real del peldaño 8 (r2, r3): los tests llamaban a valor_almacén(...)."""
        from braincontext.codetools import write_file
        from braincontext.tools import ToolContext

        ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_tilde_")))
        write_file(ctx, "pkg/__init__.py", "")
        write_file(ctx, "pkg/m.py", "def valor_almacen(inv):\n    return 0.0\n")
        write_file(ctx, "tests/__init__.py", "")
        write_file(ctx, "tests/test_m.py", "import unittest\n\nfrom pkg.m import valor_almacen\n\n\nclass TestM(unittest.TestCase):\n    pass\n")
        codigo = "def test_valor_almacén_vacio(self):\n    self.assertEqual(valor_almacén([]), 0.0)\n"
        res = _dev_tools().insertar_test(ctx, "tests/test_m.py", "TestM", "valor_almacen", codigo,
                                         funciones=[{"nombre": "valor_almacen", "modulo": "m", "archivo": "pkg/m.py"}])
        self.assertTrue(res["ok"], res)
        self.assertIn("valor_almacen([])", ctx.read_text("tests/test_m.py"))



class OrdenesDelMotorTest(unittest.TestCase):
    """ADR 0036: las órdenes de la CLI las decide el motor a partir de la lista que da el modelo."""

    def test_engine_creates_command_functions_from_the_list(self):
        contexto = (REPO / "domains" / "dev_python" / "ejemplos" / "n8_cli_inventario.md").read_text(encoding="utf-8")
        modulos = [  # como en la medición: el modelo propone un único main que lo hace todo
            {"nombre": "inventario", "funciones": [{"nombre": "valor_almacen", "tipo": "calculo", "firma": "valor_almacen(inv: list) -> float",
                                                    "descripcion": "x", "devuelve": "valor en euros", "ejemplos": []}]},
            {"nombre": "cli", "funciones": [{"nombre": "main", "firma": "main(argv: list[str]) -> int", "descripcion": "Interpreta la orden",
                                             "devuelve": "código", "efecto": "escribe mensajes por la salida", "seccion": "Módulo `cli`"}]}]
        res = _dev_tools().validar_plan(None, paquete="tienda", arquetipo="cli", contexto=contexto, modulos=modulos, max_funciones=2,
                                        ordenes=["alta", "valor", "agotados", "vender"], mensaje_orden_no_valida="Orden no válida")
        self.assertTrue(res["ok"], res["errores"])
        nombres = [f["nombre"] for f in res["funciones"]]
        self.assertEqual(nombres, ["valor_almacen", "orden_alta", "orden_valor", "orden_agotados", "main"])
        self.assertTrue(any("orden 'vender' descartada" in n for n in res["normalizaciones"]))  # solo sale en el escenario, como no válida
        main = next(f for f in res["funciones"] if f["nombre"] == "main")
        self.assertTrue(main["generada"])
        alta = next(f for f in res["funciones"] if f["nombre"] == "orden_alta")
        self.assertIn("Producto A1 dado de alta", alta["especificacion"])  # recibe la parte del contexto que la describe


class ReimplementacionRechazadaTest(unittest.TestCase):
    def test_rejected_reimplementations_count_and_the_loop_moves_on(self):
        """Peldaño 8, r3: 4 reimplementaciones rechazadas seguidas; el ciclo repetía la misma acción."""
        from braincontext import Engine

        domain = load_domain(REPO / "domains" / "dev_python", project_root=Path(tempfile.mkdtemp(prefix="bc_rr_")))
        cell = domain.cells["corregir"] if isinstance(domain.cells, dict) else next(c for c in domain.cells if c.id == "corregir")
        from braincontext.expr import evaluate
        t = "tests.test_escenarios.TestEscenarios.test_escenario_1"
        facts = {"correccion.descartados": [], "corregir.sin_efecto": False, "cambio": {"ok": False, "etiqueta": "reimplementacion", "test": t, "error": "52 líneas"},
                 "cambio.ok": False, "cambio.etiqueta": "reimplementacion", "cambio.test": t, "cambio.error": "52 líneas"}
        nuevos = evaluate(cell.writes["correccion.descartados"], facts)
        self.assertEqual(len(nuevos), 1)
        impl = f"implementacion en main no arregló {t} (siguió fallando)"
        self.assertEqual(_dev_tools().objetivo_obligado(None, [impl, impl] + nuevos, t), "implementacion")  # ya no vuelve a pedir reimplementar


class CorreccionRechazadaCuentaTest(unittest.TestCase):
    def test_rejected_corrections_lead_to_reimplementation(self):
        """Peldaño 8 (r2): 4 de 5 correcciones rechazadas y el ciclo nunca pasó a reimplementar."""
        from braincontext.expr import evaluate

        domain = load_domain(REPO / "domains" / "dev_python", project_root=Path(tempfile.mkdtemp(prefix="bc_cr_")))
        cell = domain.cells["corregir"] if isinstance(domain.cells, dict) else next(c for c in domain.cells if c.id == "corregir")
        t = "tests.test_escenarios.TestEscenarios.test_escenario_1"
        descartados = []
        for _ in range(2):
            cambio = {"ok": False, "test": t, "objetivo": "implementacion", "etiqueta": "correccion", "error": "el código está vacío"}
            facts = {"correccion.descartados": descartados, "corregir.sin_efecto": False, "cambio": cambio,
                     **{f"cambio.{k}": v for k, v in cambio.items()}}
            descartados = evaluate(cell.writes["correccion.descartados"], facts)
        self.assertEqual(_dev_tools().objetivo_obligado(None, descartados, t), "reimplementar")


class BordeDuplicadoTest(unittest.TestCase):
    """ADR 0030: ninguna función duplica un borde de entrada y salida que ya existe en el plan (peldaño 8, r2)."""

    PLAN = {"cargar_inventario": {"nombre": "cargar_inventario", "modulo": "almacen", "archivo": "tienda/almacen.py", "tipo": "entrada_salida",
                                  "efecto": "lee el inventario desde el fichero JSON de la ruta"},
            "orden_valor": {"nombre": "orden_valor", "modulo": "cli", "archivo": "tienda/cli.py", "tipo": "entrada_salida", "efecto": "escribe mensajes"}}

    def test_opening_files_outside_the_io_functions_is_rejected(self):
        codigo = ("def orden_valor(args):\n    with open('tienda.json') as f:\n        inventario = json.load(f)\n"
                  "    print(len(inventario))\n    return 0\n")
        err, _, _ = _dev_tools()._check_function(codigo, "orden_valor", ["args"], self.PLAN, "tienda/cli.py")
        self.assertIn("usa cargar_inventario(...)", err)

    def test_the_io_function_itself_and_callers_are_fine(self):
        tools = _dev_tools()
        propia = "def cargar_inventario(ruta):\n    with open(ruta) as f:\n        return json.load(f)\n"
        self.assertIsNone(tools._check_function(propia, "cargar_inventario", ["ruta"], self.PLAN, "tienda/almacen.py")[0])
        llama = "def orden_valor(args):\n    inventario = cargar_inventario('tienda.json')\n    print(len(inventario))\n    return 0\n"
        self.assertIsNone(tools._check_function(llama, "orden_valor", ["args"], self.PLAN, "tienda/cli.py")[0])


class DiferenciaSoloSiSeParecenTest(unittest.TestCase):
    def test_detail_only_when_texts_are_similar(self):
        from braincontext.codetools import run_tests, write_file
        from braincontext.tools import ToolContext

        tools = _dev_tools()
        funciones = [{"nombre": "main", "modulo": "cli", "firma": "main(argv: list[str]) -> int", "archivo": "pkg/cli.py"}]
        contexto = "`valor` escribe `Valor del almacén: 0.00 €`."
        validado = tools.validar_escenarios(None, [{"nombre": "e", "pasos": [{"orden": "valor", "salida": "Valor del almacén: 0.00 €"}]}], funciones, contexto)
        for escrito, con_detalle in (("Valor del almacén: 0.0 €", True), ("Error: [Errno 2] No such file or directory", False)):
            ctx = ToolContext(Path(tempfile.mkdtemp(prefix="bc_dif_")))
            write_file(ctx, "pkg/__init__.py", "")
            write_file(ctx, "pkg/cli.py", f"def main(argv):\n    print({escrito!r})\n    return 0\n")
            write_file(ctx, "tests/__init__.py", "")
            tools.generar_tests_escenarios(ctx, validado["escenarios"], funciones)
            mensaje = run_tests(ctx)["fallos"][0]["mensaje"]
            self.assertEqual("difieren en" in mensaje, con_detalle, mensaje)
