from app.services.code_parser import parse_python_file, parse_python_source


def test_parse_python_file_extracts_function_and_import(tmp_path):
    f = tmp_path / "main.py"
    f.write_text("import math\n\n\ndef root(n):\n    return math.sqrt(n)\n")
    chunks = parse_python_file(f, "main.py")
    func = next(c for c in chunks if c.kind == "function")
    assert func.name == "root" and (func.start_line, func.end_line) == (4, 5)
    assert func.imports == ["math"] and "math.sqrt" in func.calls


def test_classes_methods_and_relative_imports():
    src = "from .utils import helper\n\nclass A:\n    '''doc'''\n    def run(self):\n        return helper()\n"
    chunks = parse_python_source(src, "pkg/a.py")
    kinds = {(c.kind, c.name) for c in chunks}
    assert ("class", "A") in kinds and ("method", "A.run") in kinds
    module = next(c for c in chunks if c.kind == "module")
    assert module.imports == [".utils"] and module.imported_names == [".utils.helper"]
