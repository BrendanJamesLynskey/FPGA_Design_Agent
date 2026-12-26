"""The scan of a design's own Python for calls that reach outside the simulator (brief 420).

The file is read by its syntax tree: what counts is an import, a use of a banned module's member, or a banned builtin, by whatever name the file gives
it. A word that only looks like one (a variable named ``requests``, a sentence in a string or a docstring) is not a finding. A file that does not parse
is judged by the older word scan (:data:`WORDS`), which refuses more. Defence in depth, not a sandbox (docs/agent_core.md).

One place: ``agent.core.tools.scan_sources`` (before a simulation, a mutation run or a bring-up), the write tools (a file is refused when it is
written) and ``flow/hw_dry_check.py`` (the bring-up artefacts of stage 9) all call :func:`findings`.
"""

from __future__ import annotations

import ast
import json
import re
import sys
import textwrap
from pathlib import Path

#: the word scan of a file that does not parse, and the filter for strings that may hold code
WORDS = re.compile(r"\b(subprocess|os\.system|os\.popen|os\.exec\w*|os\.spawn\w*|socket|urllib|requests|http\.client|"
                   r"ctypes|shutil\.rmtree|importlib|__import__|pty|ftplib|smtplib|pickle)\b|\b(eval|exec|compile)\s*\(")

MODULES = {"subprocess", "socket", "urllib", "requests", "http.client", "ctypes", "importlib", "pty", "ftplib", "smtplib", "pickle",
           "_posixsubprocess", "_socket", "_ctypes", "_pickle", "posix"}      # the C modules under some of them
#: modules a design may import, and their members it may not use
MEMBERS = {"os": re.compile(r"system|popen|exec\w*|spawn\w*|posix_spawn\w*"), "shutil": re.compile(r"rmtree"), "http": re.compile(r"client"),
           "builtins": re.compile(r"eval|exec|compile|__import__")}
BUILTINS = {"eval", "exec", "compile", "__import__"}
#: names that lead back to the builtins or the import system from any object
INNER = {"__import__", "__builtins__", "__loader__", "__globals__", "__subclasses__"}
#: functions that take the name of a module or of a member as text
BY_NAME = {"importorskip", "patch", "import_module", "find_spec", "resolve_name", "locate", "run_module", "setattr", "delattr"}
#: modules whose namespace is not to be read by a computed name
NAMESPACES = {*MEMBERS, "sys"}
#: modules that are not the design's own: a banned module reached through one of them counts (a design's own module cannot hold one: it is scanned too)
OUTER = {*sys.stdlib_module_names, "cocotb", "cocotb_test", "pytest", "_pytest", "numpy", "yaml", "flow", "shell", "agent", "hil"}

MODEL_IMPORT = ("load the design's model with a plain import: `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))` in a file under tests/ "
                "(`.parent` in hw_checks.py), then `from model import Model`")
USE_INSTEAD = {"importlib": MODEL_IMPORT, "__import__": MODEL_IMPORT,
               "requests": "a board test talks to the board through shell.host.fpga_shell only", "socket": "a board test talks to the board through shell.host.fpga_shell only",
               "subprocess": "the flow starts the tools; a test only drives the design", "pickle": "keep test data as JSON or as Python literals"}


def banned_module(name: str) -> str | None:
    """The banned module ``name`` is or lies in (``urllib.request`` lies in ``urllib``), or None."""
    parts = name.split(".")
    return next((m for m in (".".join(parts[:i]) for i in range(1, len(parts) + 1)) if m in MODULES), None)


def _dotted(name: str) -> str | None:
    """What ``name`` (``os.system``, ``subprocess.run``) names that is banned, or None."""
    if m := banned_module(name):
        return m
    mod, _, member = name.partition(".")
    return name if mod in MEMBERS and member and MEMBERS[mod].fullmatch(member.split(".")[0]) else None


class _Scan(ast.NodeVisitor):
    def __init__(self, tree: ast.AST) -> None:
        self.found: dict[int, str] = {}                  # line -> what is refused
        self.alias: dict[str, set[str]] = {}             # a name of this file (``.x`` for an attribute) -> the modules and members it may stand for
        self.bound: set[str] = set()                     # names the file binds itself
        nodes = list(ast.walk(tree))
        for n in nodes:
            if isinstance(n, ast.Import):
                for a in n.names:
                    self.alias.setdefault(a.asname or a.name.split(".")[0], set()).add(a.name if a.asname else a.name.split(".")[0])
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                for a in n.names:
                    self.alias.setdefault(a.asname or a.name, set()).add(f"{n.module}.{a.name}")
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self.bound.add(n.name)
            elif isinstance(n, ast.arg):
                self.bound.add(n.arg)
            elif isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load):
                self.bound.add(n.id)
        pairs = [p for n in nodes for p in self._assigned(n)]
        for _ in range(8):                               # ``o = os``, then ``p = o``, in any order (a chain longer than this is not followed)
            grown = False
            for t, v in pairs:
                new = {w for w in self.what(v) if w.count(".") < 8} - self.alias.get(t, set())
                if new:
                    self.alias.setdefault(t, set()).update(new)
                    grown = True
            if not grown:
                break

    @staticmethod
    def _assigned(n: ast.AST) -> list[tuple[str, ast.expr]]:
        def pair(t: ast.AST, v: ast.expr) -> list[tuple[str, ast.expr]]:
            if isinstance(t, ast.Name):
                return [(t.id, v)]
            if isinstance(t, ast.Attribute):             # self.o = os
                return [("." + t.attr, v)]
            if isinstance(t, (ast.Tuple, ast.List)) and isinstance(v, (ast.Tuple, ast.List)) and len(t.elts) == len(v.elts):
                return [p for a, b in zip(t.elts, v.elts) for p in pair(a, b)]
            return []
        if isinstance(n, ast.Assign):
            return [p for t in n.targets for p in pair(t, n.value)]
        if isinstance(n, (ast.AnnAssign, ast.NamedExpr)) and n.value is not None:
            return pair(n.target, n.value)
        if isinstance(n, ast.arguments):                 # def f(o=os)
            pos = [*n.posonlyargs, *n.args]
            return [(a.arg, d) for a, d in [*zip(pos[len(pos) - len(n.defaults):], n.defaults), *zip(n.kwonlyargs, n.kw_defaults)] if d is not None]
        return []

    def what(self, e: ast.AST | None) -> set[str]:
        """The dotted names of the modules or members an expression may stand for, as far as this file says; empty when it is no such thing."""
        if isinstance(e, ast.Name):
            return self.alias.get(e.id, set())
        if isinstance(e, ast.NamedExpr):
            return self.what(e.value)
        if isinstance(e, ast.Attribute):
            return {f"{b}.{e.attr}" for b in self.what(e.value)} | self.alias.get("." + e.attr, set())
        if isinstance(e, ast.Subscript) and "sys.modules" in self.what(e.value):
            return {t} if (t := _text(e.slice)) else set()
        if isinstance(e, ast.Call) and e.args:
            if "sys.modules.get" in self.what(e.func):
                return {t} if (t := _text(e.args[0])) else set()
            if isinstance(e.func, ast.Name) and e.func.id == "getattr" and len(e.args) > 1 and (name := _text(e.args[1])):
                return {f"{b}.{name}" for b in self.what(e.args[0])}
        return set()

    def add(self, n: ast.AST, what: str) -> None:
        self.found.setdefault(getattr(n, "lineno", 1), what)

    def _member(self, n: ast.AST) -> None:
        for name in sorted(self.what(n)):
            if hit := _dotted(name):
                return self.add(n, hit)
            parts = name.split(".")                      # a banned module reached through another (``shutil.os.system``) is the same module
            if parts[0] in OUTER:
                for i in range(1, len(parts)):
                    if hit := _dotted(".".join(parts[i:])):
                        return self.add(n, hit)

    def visit_Import(self, n: ast.Import) -> None:
        for a in n.names:
            if m := banned_module(a.name):
                self.add(n, m)

    def visit_ImportFrom(self, n: ast.ImportFrom) -> None:
        if n.level or not n.module:
            return
        for a in n.names:
            if hit := _dotted(f"{n.module}.{a.name}") or (f"{n.module}.*" if a.name == "*" and n.module in MEMBERS else None):
                self.add(n, hit)

    def visit_Attribute(self, n: ast.Attribute) -> None:
        self._member(n)
        if n.attr in INNER or (n.attr == "__dict__" and self.what(n.value) & NAMESPACES):
            self.add(n, n.attr)
        self.generic_visit(n)

    def visit_Subscript(self, n: ast.Subscript) -> None:
        self._member(n)
        if ("sys.modules" in self.what(n.value) and isinstance(n.ctx, ast.Load) and _text(n.slice) is None
                and not (isinstance(n.slice, ast.Name) and n.slice.id == "__name__")):
            self.add(n, "sys.modules by a computed name")
        self.generic_visit(n)

    def visit_Name(self, n: ast.Name) -> None:
        if not isinstance(n.ctx, ast.Load):
            return
        if n.id in INNER or (n.id in BUILTINS and n.id not in self.bound):
            self.add(n, n.id)
        self._member(n)

    def visit_Call(self, n: ast.Call) -> None:
        f = n.func
        called = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
        if isinstance(f, ast.Name) and f.id in BUILTINS:
            self.add(n, f.id)
        self._member(n)
        base = self.what(n.args[0]) if n.args else set()
        if called in ("getattr", "vars", "__getattribute__") and base & NAMESPACES and (called == "vars" or len(n.args) < 2 or _text(n.args[1]) is None):
            self.add(n, f"{called} on {sorted(base & NAMESPACES)[0]}")
        if "sys.modules.get" in self.what(f) and n.args and _text(n.args[0]) is None:
            self.add(n, "sys.modules by a computed name")
        if called in BY_NAME or (called == "object" and isinstance(f, ast.Attribute)):      # mock.patch("os.system"), mock.patch.object(os, "system")
            for a in n.args:
                name = _text(a)
                for hit in filter(None, [_dotted(name), *(_dotted(f"{b}.{name}") for b in sorted(base))] if name else []):
                    self.add(a, hit)
        self.generic_visit(n)

    def visit_Constant(self, n: ast.Constant) -> None:
        """Text is a finding only when it is a script: a string that parses as Python, imports something (or reaches for it by an inner name), and is refused by this scan."""
        if not isinstance(n.value, str):
            return
        if n.value in ("__import__", "__builtins__"):
            self.add(n, n.value)
        elif WORDS.search(n.value):
            try:
                inner = ast.parse(textwrap.dedent(n.value).strip())
            except (SyntaxError, ValueError, RecursionError, MemoryError):
                return
            if not (any(isinstance(x, (ast.Import, ast.ImportFrom)) for x in ast.walk(inner)) or any(w in n.value for w in INNER)):
                return
            scan = _Scan(inner)
            scan.visit(inner)
            if scan.found:
                self.add(n, f"{next(iter(scan.found.values()))} in a string of code")


def _text(e: ast.AST | None) -> str | None:
    return e.value if isinstance(e, ast.Constant) and isinstance(e.value, str) else None


def scan_text(text: str) -> list[tuple[int, str]]:
    """``[(line, what is refused)]`` for one Python file, by line."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        out = []
        for i, line in enumerate(text.splitlines(), 1):
            if m := WORDS.search(line.split("#", 1)[0]):
                out.append((i, (m.group(1) or m.group(2)) + " (the file does not parse, so every such word counts)"))
        return out
    scan = _Scan(tree)
    scan.visit(tree)
    return sorted(scan.found.items())


def findings(rel: str, text: str) -> list[str]:
    """One line for each refused place of ``rel``: the place, the source line, what is refused and, where there is one, what to use instead."""
    lines, out = text.splitlines(), []
    for n, what in scan_text(text):
        src = lines[n - 1].strip()[:100] if n <= len(lines) else ""
        instead = USE_INSTEAD.get(re.split(r"[. ]", what)[0])
        out.append(f"{rel}:{n}: {src} [refused: {what}" + (f"; {instead}" if instead else "") + "]")
    return out


def file_findings(design: Path, p: Path) -> list[str]:
    return findings(p.relative_to(design).as_posix(), p.read_text(errors="replace"))


REFUSED_WRITES = "build/refused_python.jsonl"     # the harness's own record: no role can write under build/


def note_refused(design: Path, rel: str, found: list[str]) -> None:
    """Keep that the write of ``rel`` was refused, so that nothing says later that its writer chose to write nothing. Never raises."""
    try:
        f = Path(design) / REFUSED_WRITES
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a") as h:
            h.write(json.dumps({"path": rel, "lines": found[:10]}) + "\n")
    except OSError:
        pass


def refused_write(design: Path, rel: str) -> list[str]:
    """The lines the last refused write of ``rel`` was refused for; [] when there was none."""
    try:
        rows = [json.loads(x) for x in (Path(design) / REFUSED_WRITES).read_text().splitlines()]
    except (OSError, ValueError):
        return []
    return next((r["lines"] for r in reversed(rows) if r.get("path") == rel), [])
