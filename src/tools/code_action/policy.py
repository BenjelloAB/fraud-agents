"""Static AST pre-check for <execute_python> code (layer 1 of the sandbox).

Allow-list only: pandas, numpy, math, statistics. Anything touching the
filesystem, network, process, reflection or dynamic code is rejected.
Layers 2-4 (container flags, :ro mount, empty env) assume this can be bypassed.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

ALLOWED_IMPORTS = frozenset({"pandas", "numpy", "math", "statistics"})
BANNED_MODULES = frozenset({
    "os", "subprocess", "socket", "urllib", "requests", "shutil", "pathlib", "sys",
    "ctypes", "importlib", "builtins", "http", "ftplib", "pickle", "io", "tempfile",
})
BANNED_NAMES = frozenset({
    "eval", "exec", "compile", "__import__", "open", "input", "breakpoint",
    "globals", "locals", "vars", "getattr", "setattr", "delattr", "memoryview",
})
# pandas / numpy I/O entry points (read or write arbitrary paths/URLs)
BANNED_ATTRS = frozenset({
    "to_csv", "to_parquet", "to_pickle", "to_excel", "to_json", "to_sql", "to_feather",
    "to_hdf", "to_html", "to_latex", "to_markdown", "to_clipboard", "to_orc", "to_stata",
    "save", "savez", "savez_compressed", "savetxt", "load", "loadtxt", "fromfile",
    "tofile", "genfromtxt", "eval", "query_sql",
})


@dataclass
class PolicyResult:
    ok: bool
    violations: list[str] = field(default_factory=list)


def check_code(code: str) -> PolicyResult:
    v: list[str] = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return PolicyResult(False, [f"syntax_error: {exc.msg}"])
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                root = a.name.split(".")[0]
                if root not in ALLOWED_IMPORTS:
                    v.append(f"import_not_allowed: {a.name}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if node.level or root not in ALLOWED_IMPORTS:
                v.append(f"import_not_allowed: {node.module}")
        elif isinstance(node, ast.Name):
            if node.id in BANNED_NAMES:
                v.append(f"banned_name: {node.id}")
            elif node.id in BANNED_MODULES:
                v.append(f"banned_module_reference: {node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__"):
                v.append(f"dunder_attribute: {node.attr}")
            elif node.attr in BANNED_ATTRS or node.attr.startswith("read_"):
                v.append(f"io_attribute: {node.attr}")
    return PolicyResult(not v, sorted(set(v)))
