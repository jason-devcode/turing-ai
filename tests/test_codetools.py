import tempfile
import unittest
from pathlib import Path

from braincontext.codetools import (
    compare_runs,
    ensure_imports,
    find_blocks,
    insert_block,
    make_dirs,
    outline,
    read_block,
    replace_block,
    run_tests,
    write_file,
)
from braincontext.tools import ToolContext, ToolError


class CodeToolsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="bc_code_"))
        self.ctx = ToolContext(self.root)
        make_dirs(self.ctx, "pkg")
        write_file(self.ctx, "pkg/__init__.py", "")
        write_file(self.ctx, "tests/__init__.py", "")
        write_file(self.ctx, "pkg/m.py", "def doble(x):\n    raise NotImplementedError\n\n\ndef triple(x):\n    return x * 3\n")
        write_file(self.ctx, "tests/test_m.py", "import unittest\n\nfrom pkg.m import doble, triple\n\n\nclass TestM(unittest.TestCase):\n    pass\n")

    def test_write_file_does_not_overwrite_and_checks_syntax(self):
        self.assertFalse(write_file(self.ctx, "pkg/m.py", "x = 1")["ok"])
        res = write_file(self.ctx, "pkg/malo.py", "def f(:\n")
        self.assertFalse(res["ok"])
        self.assertFalse((self.root / "pkg/malo.py").exists())

    def test_paths_outside_project_raise(self):
        with self.assertRaises(ToolError):
            write_file(self.ctx, "../fuera.py", "x = 1")

    def test_read_outline_and_find(self):
        self.assertEqual([b["path"] for b in outline(self.ctx, "pkg/m.py")], ["doble", "triple"])
        block = read_block(self.ctx, "pkg/m.py", {"path": "otro", "signature": "def triple(x)"})
        self.assertEqual((block["path"], block["matched_by"]), ("triple", "signature"))
        self.assertFalse(read_block(self.ctx, "pkg/m.py", "nada")["found"])
        self.assertEqual(len(find_blocks(self.ctx, "pkg/m.py", "x")), 2)

    def test_replace_with_expected_hash(self):
        stub = read_block(self.ctx, "pkg/m.py", "doble")
        conflict = replace_block(self.ctx, "pkg/m.py", "doble", "def doble(x):\n    return 2 * x", expected_hash="000000000000")
        self.assertFalse(conflict["ok"])
        self.assertIn("conflicto", conflict["error"])
        broken = replace_block(self.ctx, "pkg/m.py", "doble", "def doble(x)\n    return 2 * x", expected_hash=stub["hash"])
        self.assertIn("no compila", broken["error"])
        ok = replace_block(self.ctx, "pkg/m.py", "doble", "def doble(x):\n    return 2 * x", expected_hash=stub["hash"])
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["previous_content"], stub["content"])
        self.assertIn("return 2 * x", read_block(self.ctx, "pkg/m.py", "doble")["content"])

    def test_run_tests_and_compare(self):
        insert_block(self.ctx, "tests/test_m.py", "def test_doble(self):\n    self.assertEqual(doble(2), 4)", parent="TestM")
        insert_block(self.ctx, "tests/test_m.py", "def test_triple(self):\n    self.assertEqual(triple(2), 6)", parent="TestM")
        before = run_tests(self.ctx)
        self.assertEqual((before["ok"], before["total"], before["pasan"]), (False, 2, 1))
        fallo = before["fallos"][0]
        self.assertEqual((fallo["impl_archivo"], fallo["impl_bloque"]), ("pkg/m.py", "doble"))
        self.assertEqual((fallo["test_archivo"], fallo["test_bloque"]), ("tests/test_m.py", "TestM.test_doble"))
        self.assertIn("NotImplementedError", before["firma"])

        replace_block(self.ctx, "pkg/m.py", "doble", "def doble(x):\n    return 2 * x")
        replace_block(self.ctx, "pkg/m.py", "triple", "def triple(x):\n    return 0")
        after = run_tests(self.ctx)
        cmp = compare_runs(self.ctx, before, after)
        self.assertEqual(cmp["fixed"], ["tests.test_m.TestM.test_doble"])
        self.assertEqual(cmp["broken"], ["tests.test_m.TestM.test_triple"])
        self.assertTrue(cmp["regression"])
        self.assertFalse(compare_runs(self.ctx, None, after)["regression"])

    def test_assertion_failure_has_no_impl_frame(self):
        replace_block(self.ctx, "pkg/m.py", "doble", "def doble(x):\n    return x")
        insert_block(self.ctx, "tests/test_m.py", "def test_doble(self):\n    self.assertEqual(doble(2), 4)", parent="TestM")
        fallo = run_tests(self.ctx)["fallos"][0]
        self.assertEqual(fallo["tipo"], "fail")
        self.assertIsNone(fallo["impl_bloque"])
        self.assertEqual(fallo["test_bloque"], "TestM.test_doble")

    def test_import_error_points_to_broken_module(self):
        (self.root / "pkg/roto.py").write_text("x = 1\ndef f(:\n")
        write_file(self.ctx, "tests/test_roto.py", "import unittest\nimport pkg.roto\n")
        fallos = run_tests(self.ctx)["fallos"]
        roto = next(f for f in fallos if "test_roto" in f["test"])
        self.assertEqual(roto["impl_archivo"], "pkg/roto.py")

    def test_timeout(self):
        write_file(self.ctx, "tests/test_lento.py", "import time, unittest\n\n\nclass T(unittest.TestCase):\n    def test_x(self):\n        time.sleep(5)\n")
        res = run_tests(self.ctx, timeout=1)
        self.assertFalse(res["ok"])
        self.assertIn("timeout", res["error"])

    def test_ensure_imports_tool(self):
        self.assertEqual(ensure_imports(self.ctx, "pkg/m.py", ["import math"])["added"], ["import math"])
        self.assertEqual(ensure_imports(self.ctx, "pkg/m.py", ["import math"])["added"], [])
        self.assertFalse(ensure_imports(self.ctx, "pkg/m.py", ["x = 1"])["ok"])


if __name__ == "__main__":
    unittest.main()
