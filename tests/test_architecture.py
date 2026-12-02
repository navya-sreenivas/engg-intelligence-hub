from app.services.architecture import DependencyGraph, most_called_functions
from app.services.code_parser import parse_python_source


def test_sample_repo_graph(hub):
    g = hub.graph()
    assert g.edges["billing"] == {"calculator"} and g.edges["main"] == {"calculator"}
    assert g.dependents("calculator") == {"billing", "main"}
    assert g.summary()["cycles"] == [] and "graph LR" in g.to_mermaid()
    info = g.explain("billing")
    assert info["imports"] == ["calculator"] and "leaf" not in info["role"]
    assert most_called_functions(hub.chunks())[0]["function"] in {"multiply", "add"}


def test_package_relative_imports_cycles_and_external():
    chunks = (parse_python_source("from . import b\nimport requests\n", "pkg/a.py")
              + parse_python_source("from pkg.a import x\n", "pkg/b.py")
              + parse_python_source("", "pkg/__init__.py"))
    g = DependencyGraph(chunks)
    assert g.edges["pkg.a"] >= {"pkg.b"} and g.edges["pkg.b"] >= {"pkg.a"}
    assert g.cycles() == [["pkg.a", "pkg.b"]]
    assert g.external["pkg.a"] == {"requests"}
