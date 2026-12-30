"""A bench that writes straight to a two-way (``inout``) pin of the simulated top is refused before the build (brief 503).

Measured (cocotb 2.0.1, Icarus 12.0, Verilator 5.048): under Icarus the write overrides the design's own drive until that driver changes; under Verilator the design
can read a constant 0, and a single bit of a packed bus cannot be written at all. A wrapper with resolved nets (``tri1``, one driver a side) as the top works.

:func:`check` reads the top's ports from the sources and the bench's Python by its syntax tree, following aliases, containers, helpers, classes and imported modules
of the design or the repository. Three answers:

* ``writes``     a write to a two-way pin of the top, with file and line: ``flow/cocotb_run.py`` fails the run with :func:`refusal`;
* ``not_judged`` the top or a write cannot be resolved (a computed signal name, a handle passed to code that cannot be read, a VHDL top): a warning, never a pass;
* ``swallowed``  a signal write inside a broad ``except`` that does not raise: a warning only.

It cannot see a write through a hierarchical path into a design below a wrapper (``dut.u_dut.sda``), one a simulator script or SystemVerilog code makes, or one
made through ``exec``. It does not order assignments: a name that ever held a pin counts as that pin wherever it is written.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
DUT, ANY = "DUT", "?"          # tags: the top's handle; a signal of the top whose name cannot be worked out
_DIRS = {"input", "output", "inout", "ref"}
_SETTERS = {"set", "setimmediatevalue", "_set_value"}
#: calls that take a handle and cannot write it
_READERS = {"RisingEdge", "FallingEdge", "Edge", "ValueChange", "ClockCycles", "Timer", "First", "Combine", "with_timeout", "int", "str", "bool", "len", "print",
            "repr", "format", "hex", "bin", "isinstance", "hasattr", "dir", "id", "type", "info", "debug", "warning", "error", "getattr", "range", "dict"}
_PASS_ON = {"list", "tuple", "set", "sorted", "reversed", "enumerate", "zip", "iter", "next"}
_FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_USES_COCOTB = re.compile(r"^\s*(?:from|import)\s+cocotb(?:ext)?\b", re.M)
_FLOWS = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr, ast.For, ast.AsyncFor, ast.Return, ast.Call)
_SPACE, _ENDMODULE, _INOUT = re.compile(r"\s*"), re.compile(r"\bendmodule\b"), re.compile(r"(?<![\w$])inout\b([^;]*);")


# --- the top's ports --------------------------------------------------------------------------------------------------

def _clean(text: str) -> str:
    """Comments, strings, attributes and compiler directives blanked."""
    text = re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"', " ", text, flags=re.S)
    text = re.sub(r"\(\*(?!\s*\)).*?\*\)", " ", text, flags=re.S)
    return re.sub(r"`(?:ifn?def|elsif)\s+\w+|`(?:else|endif|default_nettype\s+\w+|timescale[^\n]*)", " ", text)


def _closing(text: str, i: int) -> int:
    """The index of the bracket that closes the one at ``text[i]``."""
    depth = 0
    for j in range(i, len(text)):
        depth += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(text[j], 0)
        if not depth:
            return j
    return len(text)


def _split(text: str) -> list[str]:
    out, depth, last = [], 0, 0
    for i, c in enumerate(text):
        depth += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(c, 0)
        if c == "," and not depth:
            out.append(text[last:i])
            last = i + 1
    return [*out, text[last:]]


def _name(item: str) -> str | None:
    item = re.sub(r"\[[^\[\]]*(?:\[[^\[\]]*\])?[^\[\]]*\]", " ", item.split("=")[0])
    ids = re.findall(r"(?<![\w$'`])[A-Za-z_]\w*", item)
    return ids[-1] if ids else None


def _module_inouts(text: str, top: str) -> set[str] | None:
    """The inout ports of ``module top`` in ``text`` (cleaned); None when the module is not in it."""
    found: set[str] | None = None
    for m in re.finditer(rf"\b(?:module|macromodule)\s+(?:(?:automatic|static)\s+)?{re.escape(top)}(?![\w$])", text):
        found = found or set()
        i = m.end()
        while True:
            i = _SPACE.match(text, i).end()
            if text.startswith("import", i):
                i = text.index(";", i) + 1
            elif text.startswith("#", i):
                i = _closing(text, text.index("(", i)) + 1
            else:
                break
        ansi, direction = False, ""
        if text.startswith("(", i):
            for item in _split(text[i + 1:_closing(text, i)]):
                first = item.split()[:1]
                if first and first[0] in _DIRS:
                    direction, ansi = first[0], True
                if direction == "inout" and (n := _name(item)):
                    found.add(n)
        if not ansi:                                          # non-ANSI: the directions are declared in the body
            end = _ENDMODULE.search(text, i)
            for d in _INOUT.finditer(text, i, end.start() if end else len(text)):
                found |= {n for item in _split(d.group(1)) if (n := _name(item))}
    return found


def top_inouts(sources: Iterable[Path], toplevel: str) -> tuple[set[str], str]:
    """``(inout ports of the top, "")``, or ``(set(), why)`` when that cannot be told. No ``inout`` anywhere in the sources answers itself."""
    texts, vhdl = [], []
    for s in map(Path, sources):
        try:
            t = s.read_text(errors="replace")
        except OSError as e:
            return set(), f"a source cannot be read ({e})"
        if s.suffix.lower() in (".vhd", ".vhdl"):
            vhdl.append(re.sub(r"--[^\n]*", " ", t))
        else:
            texts.append(_clean(t))
    if not any(re.search(r"(?<![\w$])inout(?![\w$])", t, re.I) for t in [*texts, *vhdl]):
        return set(), ""
    found: set[str] | None = None
    for t in texts:
        if (got := _module_inouts(t, toplevel)) is not None:
            found = (found or set()) | got
    if found is None:
        return set(), f"the ports of the top `{toplevel}` are not read (VHDL, generated or included) and a source has an `inout`"
    return found, ""


# --- the bench --------------------------------------------------------------------------------------------------------

def bench_modules(test_module: str | list[str], test_dir: Path, roots: Iterable[Path]) -> tuple[list[tuple[Path, ast.Module]], list[str]]:
    """The bench's modules and every module they import from the test folder, the design or the repository; and the names that could not be read."""
    test_dir = Path(test_dir).resolve()
    dirs = [test_dir, *(Path(r).resolve() for r in roots)]
    own = [d for d in dirs if d != ROOT]
    todo = [(m, test_dir, True) for m in ([test_module] if isinstance(test_module, str) else test_module)]
    seen: set[Path] = set()
    out, unread = [], []
    while todo:
        name, here, must = todo.pop()
        parts = [x for x in name.split(".") if x not in ("", "*")]           # ``from . import x`` has no module name
        if not parts:
            continue
        rel = Path(*parts)
        f = next((p for d in [here, *dirs] for p in (d / rel.with_suffix(".py"), d / rel / "__init__.py") if p.is_file()), None)
        if f is None:
            if must:
                unread.append(name)
            continue
        if (f := f.resolve()) in seen:
            continue
        seen.add(f)
        try:
            src = f.read_text(errors="replace")
            if not must and not any(f.is_relative_to(d) for d in own) and not _USES_COCOTB.search(src):
                continue                                      # the repository's flow code is no helper of a bench: following it reads the whole flow
            tree = ast.parse(src)
        except (OSError, SyntaxError):
            unread.append(name)
            continue
        out.append((f, tree))
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                todo += [(a.name, f.parent, False) for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                base = f.parents[n.level - 1] if n.level else f.parent
                mod = n.module or ""
                todo += [(mod, base, False), *((f"{mod}.{a.name}".lstrip("."), base, False) for a in n.names)]
    return out, unread


def _last(e: ast.AST) -> str:
    return e.id if isinstance(e, ast.Name) else e.attr if isinstance(e, ast.Attribute) else ""


class _Bench:
    """Which names can hold a two-way pin of the top: a fixpoint over every assignment, call and loop of the bench's modules."""

    def __init__(self, modules: list[tuple[Path, ast.Module]], inouts: set[str]):
        self.inouts = inouts
        self.funcs: dict[str, list[ast.AST]] = {}
        self.classes: dict[str, list[ast.ClassDef]] = {}
        self.parent: dict[int, ast.AST] = {}                  # node -> the function or module whose names it uses
        self.file: dict[int, Path] = {}
        self.env: dict[tuple[int, str], set[str]] = {}
        self.attrs: dict[str, dict[str, set[str]]] = {}       # attribute -> class that set it on ``self`` ("" otherwise) -> tags
        self.inside: dict[int, ast.ClassDef] = {}
        self.returns: dict[int, set[str]] = {}
        self.nodes: list[ast.AST] = []
        for f, tree in modules:
            self.file[id(tree)] = f
            self._index(tree, tree)
        self.changed = True
        rounds = 0
        flows = [n for n in self.nodes if isinstance(n, _FLOWS)]
        while self.changed and rounds < 12:
            self.changed, rounds = False, rounds + 1
            for n in flows:
                self._flow(n)

    def _index(self, node: ast.AST, scope: ast.AST) -> None:
        for c in ast.iter_child_nodes(node):
            self.parent[id(c)] = scope
            if isinstance(c, ast.ClassDef):
                self.inside[id(c)] = c
            elif id(node) in self.inside:
                self.inside[id(c)] = self.inside[id(node)]
            self.file[id(c)] = self.file[id(scope)]
            self.nodes.append(c)
            if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.funcs.setdefault(c.name, []).append(c)
                if any(_last(d.func if isinstance(d, ast.Call) else d) == "test" for d in c.decorator_list) and c.args.args:
                    self._add(self.env, (id(c), c.args.args[0].arg), {DUT})
            elif isinstance(c, ast.ClassDef):
                self.classes.setdefault(c.name, []).append(c)
            self._index(c, c if isinstance(c, _FUNCS) else scope)

    def _add(self, table: dict, key: Any, tags: set[str]) -> None:
        have = table.setdefault(key, set())
        if tags - have:
            have |= tags
            self.changed = True

    def _lookup(self, name: str, at: ast.AST) -> set[str]:
        scope = self.parent.get(id(at))
        while scope is not None:
            if (id(scope), name) in self.env:
                return self.env[id(scope), name] | ({DUT} if name == "dut" else set())
            scope = self.parent.get(id(scope))
        return {DUT} if name == "dut" else set()

    def _attr(self, e: ast.Attribute, at: ast.AST) -> set[str]:
        """What the attribute can hold: on ``self``, what its own class (or a class it is built on) set; on another object, what any class set."""
        by_class = self.attrs.get(e.attr, {})
        own = self.inside.get(id(at))
        if not (isinstance(e.value, ast.Name) and e.value.id in ("self", "cls") and own):
            return set().union(*by_class.values(), set())
        names, todo = {""}, [own]
        while todo:
            c = todo.pop()
            if c.name not in names:
                names.add(c.name)
                todo += [k for b in c.bases for k in self.classes.get(_last(b), [])]
        return set().union(*[by_class.get(n, set()) for n in names], set())

    def _member(self, name_tags: set[str]) -> set[str]:
        """The pins a signal name of these tags can be."""
        names = {t[2:] for t in name_tags if t.startswith("S:")}
        return {f"P:{n}" for n in names & self.inouts} if names else {ANY}

    def tags(self, e: ast.AST | None, at: ast.AST) -> set[str]:
        if e is None:
            return set()
        if isinstance(e, ast.Name):
            return self._lookup(e.id, at)
        if isinstance(e, ast.Constant):
            return {f"S:{e.value}"} if isinstance(e.value, str) and len(e.value) < 80 else set()
        if isinstance(e, ast.Attribute):
            base = self.tags(e.value, at)
            if e.attr == "dut":
                return {DUT}
            if DUT in base and e.attr in self.inouts:
                return {f"P:{e.attr}"}
            if e.attr != "value" and (isinstance(e.value, ast.Name) and e.value.id in ("self", "cls") or not base):
                return self._attr(e, at)
            return set()
        if isinstance(e, ast.Subscript):
            base = self.tags(e.value, at)
            if DUT in base:
                return self._member(self.tags(e.slice, at))
            return {t for t in base if not t.startswith("S:")}
        if isinstance(e, ast.Call):
            return self._call_tags(e, at)
        if isinstance(e, (ast.Await, ast.Starred)):
            return self.tags(e.value, at)
        if isinstance(e, ast.NamedExpr):
            return self.tags(e.value, at)
        if isinstance(e, (ast.List, ast.Tuple, ast.Set)):
            return set().union(*[self.tags(x, at) for x in e.elts], set())
        if isinstance(e, ast.Dict):
            return set().union(*[self.tags(x, at) for x in [*e.keys, *e.values] if x is not None], set())
        if isinstance(e, ast.IfExp):
            return self.tags(e.body, at) | self.tags(e.orelse, at)
        if isinstance(e, ast.BoolOp):
            return set().union(*[self.tags(x, at) for x in e.values])
        if isinstance(e, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            for g in e.generators:
                self._loop(g.target, g.iter, at)
            return self.tags(e.value if isinstance(e, ast.DictComp) else e.elt, at)
        return set()

    def _call_tags(self, c: ast.Call, at: ast.AST) -> set[str]:
        name = _last(c.func)
        base = self.tags(c.func.value, at) if isinstance(c.func, ast.Attribute) else set()
        if name == "getattr" and len(c.args) >= 2 and DUT in self.tags(c.args[0], at):
            return self._member(self.tags(c.args[1], at))
        if name == "_id" and c.args and DUT in base:
            return self._member(self.tags(c.args[0], at))
        if name in _PASS_ON:
            return set().union(*[self.tags(a, at) for a in c.args], set())
        if name in ("values", "items", "keys", "get", "pop", "copy"):
            return set(base)
        out: set[str] = set()
        for f in self.funcs.get(name, []):
            out |= self.returns.get(id(f), set())
        return out

    def _bind(self, target: ast.AST, tags: set[str], at: ast.AST) -> None:
        if not tags:
            return
        if isinstance(target, ast.Name):
            self._add(self.env, (id(self.parent[id(at)]), target.id), tags)
        elif isinstance(target, ast.Attribute) and target.attr != "value":
            own = self.inside.get(id(at))
            of_self = own and isinstance(target.value, ast.Name) and target.value.id in ("self", "cls")
            self._add(self.attrs.setdefault(target.attr, {}), own.name if of_self else "", tags)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for t in target.elts:
                self._bind(t, tags, at)
        elif isinstance(target, (ast.Starred, ast.Subscript)):
            self._bind(target.value, tags, at)

    def _assign(self, target: ast.AST, value: ast.AST, at: ast.AST) -> None:
        """``a, b = x, y`` and ``for a, b in zip(xs, ys)`` give each name its own value, not every value."""
        if isinstance(target, (ast.Tuple, ast.List)) and not any(isinstance(t, ast.Starred) for t in target.elts):
            if isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts):
                for t, v in zip(target.elts, value.elts):
                    self._assign(t, v, at)
                return
        self._bind(target, self.tags(value, at), at)

    def _loop(self, target: ast.AST, iterable: ast.AST, at: ast.AST) -> None:
        if isinstance(target, (ast.Tuple, ast.List)):
            n = len(target.elts)
            if isinstance(iterable, (ast.Tuple, ast.List)) and iterable.elts and all(isinstance(x, (ast.Tuple, ast.List)) and len(x.elts) == n for x in iterable.elts):
                for x in iterable.elts:
                    self._assign(target, x, at)
                return
            if isinstance(iterable, ast.Call) and _last(iterable.func) == "zip" and len(iterable.args) == n:
                for t, a in zip(target.elts, iterable.args):
                    self._loop(t, a, at)
                return
            if isinstance(iterable, ast.Call) and _last(iterable.func) == "enumerate" and n == 2 and iterable.args:
                self._loop(target.elts[1], iterable.args[0], at)
                return
        self._bind(target, self.tags(iterable, at), at)

    def _flow(self, n: ast.AST) -> None:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                self._assign(t, n.value, n)
        elif isinstance(n, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            self._bind(n.target, self.tags(n.value, n), n)
        elif isinstance(n, (ast.For, ast.AsyncFor)):
            self._loop(n.target, n.iter, n)
        elif isinstance(n, ast.Return) and n.value is not None:
            self._add(self.returns, id(self.parent[id(n)]), self.tags(n.value, n))
        elif isinstance(n, ast.Call):
            if isinstance(n.func, ast.Attribute) and n.func.attr in ("append", "extend", "add", "insert", "update", "setdefault"):
                for a in n.args:
                    self._bind(n.func.value, self.tags(a, n), n)
            for f, skip in self._targets(n):
                params = [*f.args.posonlyargs, *f.args.args][skip:]
                for p, a in zip(params, n.args):
                    self._add(self.env, (id(f), p.arg), self.tags(a, n))
                named = {p.arg for p in [*params, *f.args.kwonlyargs]}
                for k in n.keywords:
                    if k.arg in named:
                        self._add(self.env, (id(f), k.arg), self.tags(k.value, n))
                if f.args.vararg:
                    for a in n.args[len(params):]:
                        self._add(self.env, (id(f), f.args.vararg.arg), self.tags(a, n))

    def _targets(self, c: ast.Call) -> list[tuple[ast.AST, int]]:
        """The functions of the bench a call can run, with how many parameters the call does not pass (``self``)."""
        name = _last(c.func)
        out = []
        own = self.inside.get(id(c))
        for cls in [own] if name == "cls" and own else self.classes.get(name, []):
            out += [(f, 1) for f in cls.body if isinstance(f, ast.FunctionDef) and f.name == "__init__"]
        for f in self.funcs.get(name, []):
            args = f.args.args
            out.append((f, 1 if isinstance(c.func, ast.Attribute) and args and args[0].arg in ("self", "cls") else 0))
        return out

    def _where(self, n: ast.AST, pin: str, how: str = "") -> dict[str, Any]:
        return {"file": self.file[id(n)], "line": n.lineno, "pin": pin, "how": how}

    def writes(self) -> tuple[list[dict], list[dict]]:
        """``(writes to two-way pins, what cannot be decided)``."""
        hits, unsure = [], []

        def judge(handle: ast.AST, n: ast.AST) -> None:
            t = self.tags(handle, n)
            for x in sorted(t):
                if x.startswith("P:"):
                    hits.append(self._where(n, x[2:]))
            if ANY in t:
                unsure.append(self._where(n, "", "a write to a signal whose name is computed"))

        for n in self.nodes:
            if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                if isinstance(n.value, ast.Call) and _last(n.value.func) == "Release":
                    continue
                stack = list(n.targets) if isinstance(n, ast.Assign) else [n.target]
                while stack:
                    t = stack.pop()
                    if isinstance(t, (ast.Tuple, ast.List)):
                        stack += t.elts
                        continue
                    while isinstance(t, ast.Subscript):
                        t = t.value
                    if isinstance(t, ast.Attribute) and t.attr == "value":
                        judge(t.value, n)
            elif isinstance(n, ast.Expr) and isinstance(n.value, ast.Compare) and isinstance(n.value.ops[0], ast.LtE):
                judge(n.value.left, n)
            elif isinstance(n, ast.Call):
                name = _last(n.func)
                if isinstance(n.func, ast.Attribute) and name in _SETTERS:
                    if not (n.args and isinstance(n.args[0], ast.Call) and _last(n.args[0].func) == "Release"):
                        judge(n.func.value, n)
                elif name == "Clock" and n.args:
                    judge(n.args[0], n)
                elif name == "setattr" and len(n.args) == 3 and "S:value" in self.tags(n.args[1], n):
                    judge(n.args[0], n)
                elif name not in _READERS | _PASS_ON and name not in ("append", "extend", "add", "insert", "update", "setdefault") and not self._targets(n):
                    for a in [*n.args, *(k.value for k in n.keywords)]:
                        t = self.tags(a, n)
                        pins = sorted(x[2:] for x in t if x.startswith("P:"))
                        if pins or DUT in t:
                            what = f"pin `{pins[0]}`" if pins else "the top's handle"
                            unsure.append(self._where(n, "", f"{what} is passed to `{name or 'a computed call'}`, which this check cannot read"))
                            break
        return hits, unsure

    def swallowed(self) -> list[dict]:
        """Signal writes inside a ``try`` (or ``suppress``) that catches everything and goes on."""
        writers = {name for name, fs in self.funcs.items() if any(self._is_write(x) for f in fs for x in ast.walk(f))}
        out = []
        for n in self.nodes:
            if isinstance(n, ast.Try) or type(n).__name__ == "TryStar":
                broad = [h for h in n.handlers if h.type is None or any(_last(x) in ("Exception", "BaseException") for x in
                                                                        (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]))]
                if not broad or all(self._reports(h) for h in broad):
                    continue
                body = n.body
            elif isinstance(n, (ast.With, ast.AsyncWith)) and any(
                    isinstance(i.context_expr, ast.Call) and _last(i.context_expr.func) == "suppress"
                    and any(_last(a) in ("Exception", "BaseException") for a in i.context_expr.args) for i in n.items):
                body = n.body
            else:
                continue
            awaited = {id(y.value) for s in body for y in ast.walk(s) if isinstance(y, ast.Await)}
            for x in (y for s in body for y in ast.walk(s)):
                # a helper of the bench that writes: called by its own name, or awaited (``f.read()`` of a file is no bus read)
                if self._is_write(x) or (isinstance(x, ast.Call) and _last(x.func) in writers and (isinstance(x.func, ast.Name) or id(x) in awaited)):
                    out.append(self._where(x, ""))
                    break
        return out

    @staticmethod
    def _is_write(x: ast.AST) -> bool:
        if isinstance(x, (ast.Assign, ast.AugAssign)):
            for t in x.targets if isinstance(x, ast.Assign) else [x.target]:
                while isinstance(t, ast.Subscript):
                    t = t.value
                if isinstance(t, ast.Attribute) and t.attr == "value":
                    return True
        return isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr == "setimmediatevalue"

    @staticmethod
    def _reports(h: ast.ExceptHandler) -> bool:
        return any(isinstance(x, (ast.Raise, ast.Assert)) or (isinstance(x, ast.Call) and _last(x.func) == "fail") for s in h.body for x in ast.walk(s))


# --- the answer -------------------------------------------------------------------------------------------------------

def check(sources: Iterable[Path], toplevel: str, test_module: str | list[str], test_dir: Path, design: Path | None = None) -> dict[str, Any]:
    """``{"inouts", "writes", "not_judged", "swallowed"}`` of one simulator run; lines are ``file:line: text``."""
    roots = [*([Path(design) / "tests", Path(design) / "verif", Path(design)] if design else []), ROOT]
    res: dict[str, Any] = {"inouts": [], "writes": [], "not_judged": [], "swallowed": []}
    inouts, why = top_inouts(sources, toplevel)
    res["inouts"] = sorted(inouts)
    if why:
        res["not_judged"].append(why)
    modules, unread = bench_modules(test_module, test_dir, roots)
    bench = _Bench(modules, inouts)

    def at(r: dict) -> str:
        f = r["file"]
        base = next((b for b in [*([Path(design).resolve()] if design else []), Path(test_dir).resolve(), ROOT] if f.is_relative_to(b)), None)
        return f"{f.relative_to(base) if base else f}:{r['line']}"

    res["swallowed"] = sorted({f"{at(r)}: a signal write whose errors a broad `except` swallows: a write that fails is not seen" for r in bench.swallowed()})
    if inouts:
        hits, unsure = bench.writes()
        res["writes"] = sorted({f"{at(r)}: writes the two-way pin `{r['pin']}`" for r in hits})
        res["not_judged"] += sorted({f"{at(r)}: {r['how']}" for r in unsure}) + [f"the bench module `{m}` could not be read" for m in unread]
    return res


def refusal(toplevel: str, writes: list[str]) -> str:
    return (f"the simulation did not start: the bench writes straight to a two-way (inout) pin of its top `{toplevel}`. Simulators do not resolve such a write with "
            "the design's own drive (it overrides the design, is lost, or cannot reach one bit of a bus), so nothing the bench reports about the pin is evidence.\n"
            + "".join(f"  {w}\n" for w in writes[:10])
            + "Remedy: change the bench, not the design. Add a small SystemVerilog wrapper in tests/ and simulate it as the top: one resolved net for each two-way "
              "line (`tri1` where the board pulls it up, else `wire`), the design connected to the net, one driver a side (for example "
              "`assign sda_w = sda_low_i ? 1'b0 : 1'bz;`). The bench writes only the wrapper's one-way inputs and reads the net or an output of it.")
