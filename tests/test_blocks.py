import unittest

from braincontext.blocks import (
    BlockError,
    content_hash,
    ensure_imports_in_text,
    find_block,
    insert_in_text,
    locate_line,
    parse_blocks,
    python_syntax_error,
    reindent,
    replace_in_text,
)

PY = '''"""Módulo."""
import os
import re

LIMITE = 3


@dec
def f(a: int) -> int:
    return a


class C(Base):
    def m(self):
        return 1

    def n(self):
        pass


class T:
    pass


if __name__ == "__main__":
    f(1)
'''

MD = """Intro del documento.

# Requisitos
Texto general.

## Reglas
- regla 1

```python
# esto no es un encabezado
x = 1
```

# Anexo
fin
"""


def paths(blocks):
    return [b.path for b in blocks]


class ParsePythonTest(unittest.TestCase):
    def test_blocks_and_kinds(self):
        blocks = parse_blocks(PY, "m.py")
        self.assertEqual(paths(blocks), ["__doc__", "imports", "LIMITE", "f", "C", "C.m", "C.n", "T", "__main__"])
        f = blocks[3]
        self.assertEqual((f.kind, f.signature), ("function", "def f(a: int) -> int"))
        self.assertTrue(f.content.startswith("@dec"))  # el decorador forma parte del bloque
        self.assertEqual(blocks[5].indent, 4)

    def test_duplicate_paths_are_numbered(self):
        blocks = parse_blocks("def f():\n    pass\n\n\ndef f():\n    return 1\n", "m.py")
        self.assertEqual(paths(blocks), ["f", "f#2"])

    def test_invalid_python_falls_back_to_paragraphs(self):
        blocks = parse_blocks("def f(:\n    pass\n\nx = 1\n", "m.py")
        self.assertEqual(paths(blocks), ["p#1", "p#2"])
        self.assertIn("syntax_error", blocks[0].extra)

    def test_hash_ignores_trailing_whitespace(self):
        self.assertEqual(content_hash("a = 1  \n\n"), content_hash("a = 1"))


class ParseMarkdownTest(unittest.TestCase):
    def test_sections_and_code(self):
        blocks = parse_blocks(MD, "r.md")
        self.assertEqual(paths(blocks), ["__preambulo__", "Requisitos", "Requisitos/Reglas", "Requisitos/Reglas/code#1", "Anexo"])
        reglas = blocks[2]
        self.assertIn("```python", reglas.content)  # la sección incluye su bloque de código
        self.assertNotIn("# Anexo", reglas.content)

    def test_text_paragraphs(self):
        self.assertEqual(paths(parse_blocks("uno\ndos\n\n\ntres\n", "notas.txt")), ["p#1", "p#2"])


class FindTest(unittest.TestCase):
    def setUp(self):
        self.blocks = parse_blocks(PY, "m.py")

    def test_by_path(self):
        self.assertEqual(find_block(self.blocks, "C.m")[1], "path")

    def test_by_hash_when_renamed(self):
        h = find_block(self.blocks, "C.m")[0].hash
        block, how = find_block(self.blocks, {"path": "Otra.metodo", "hash": h})
        self.assertEqual((block.path, how), ("C.m", "hash"))

    def test_by_signature(self):
        block, how = find_block(self.blocks, {"path": "zzz", "signature": "def f(a:int)->int"})
        self.assertEqual((block.path, how), ("f", "signature"))

    def test_by_name_when_moved_to_other_class(self):
        block, how = find_block(self.blocks, "D.n")
        self.assertEqual((block.path, how), ("C.n", "name"))

    def test_not_found(self):
        self.assertEqual(find_block(self.blocks, "nada"), (None, "not_found"))

    def test_lines_do_not_matter(self):
        moved = "# comentario\n" * 10 + PY
        block, how = find_block(parse_blocks(moved, "m.py"), {"path": "f", "hash": find_block(self.blocks, "f")[0].hash})
        self.assertEqual(how, "path")
        self.assertEqual(block.hash, find_block(self.blocks, "f")[0].hash)

    def test_locate_line_returns_innermost(self):
        self.assertEqual(locate_line(self.blocks, 15).path, "C.m")


class EditTest(unittest.TestCase):
    def setUp(self):
        self.blocks = parse_blocks(PY, "m.py")

    def test_replace_method_reindents(self):
        block, _ = find_block(self.blocks, "C.n")
        text = replace_in_text(PY, block, "def n(self):\n    return 2")
        self.assertIsNone(python_syntax_error(text))
        self.assertIn("    def n(self):\n        return 2\n", text)

    def test_replace_strips_markdown_fences(self):
        block, _ = find_block(self.blocks, "f")
        text = replace_in_text(PY, block, "```python\ndef f(a: int) -> int:\n    return a * 2\n```")
        self.assertNotIn("```", text)
        self.assertIsNone(python_syntax_error(text))

    def test_insert_into_class_replaces_pass(self):
        text = insert_in_text(PY, self.blocks, "def test_x(self):\n    self.assertTrue(True)", "python", parent="T")
        new = parse_blocks(text, "m.py")
        self.assertIn("T.test_x", paths(new))
        self.assertNotIn("pass", find_block(new, "T")[0].content)

    def test_insert_into_class_with_methods_appends(self):
        text = insert_in_text(PY, self.blocks, "def o(self):\n    return 3", "python", parent="C")
        self.assertEqual([p for p in paths(parse_blocks(text, "m.py")) if p.startswith("C.")], ["C.m", "C.n", "C.o"])

    def test_insert_after_and_at_end(self):
        text = insert_in_text(PY, self.blocks, "def g():\n    return 0", "python", after="f")
        self.assertEqual(paths(parse_blocks(text, "m.py"))[3:5], ["f", "g"])
        text = insert_in_text(PY, self.blocks, "def z():\n    return 0", "python")
        self.assertEqual(paths(parse_blocks(text, "m.py"))[-1], "z")

    def test_insert_into_non_class_fails(self):
        with self.assertRaises(BlockError):
            insert_in_text(PY, self.blocks, "x = 1", "python", parent="f")

    def test_ensure_imports(self):
        text, added = ensure_imports_in_text(PY, self.blocks, ["import os", "from math import floor", "import json"])
        self.assertEqual(added, ["from math import floor", "import json"])
        self.assertIn("import re\nfrom math import floor\nimport json\n", text)
        with self.assertRaises(BlockError):
            ensure_imports_in_text(PY, self.blocks, ["print('x')"])

    def test_ensure_imports_without_imports_block(self):
        text, _ = ensure_imports_in_text("def f():\n    pass\n", parse_blocks("def f():\n    pass\n", "m.py"), ["import os"])
        self.assertTrue(text.startswith("import os\n"))
        self.assertIsNone(python_syntax_error(text))

    def test_reindent(self):
        self.assertEqual(reindent("    a\n\n    b", 8), "        a\n\n        b\n")


if __name__ == "__main__":
    unittest.main()
