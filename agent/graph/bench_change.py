"""Brief 467: a bench that is changed after it has run is compared with the one that ran, requirement by requirement (docs/traceability.md).

A bench's writer can also mend a failure by checking less, and every test still passes. So:

1. :func:`ran` keeps the bench each time the gate has simulated it, in ``<run>/bench_changes/``, outside the design, where no role can write.
2. :func:`compare`, after the roles of a stage-2 visit, finds the requirements whose tests (with all the helpers and constants they use) differ from the version
   they are held against, and lists by code what got smaller or wider: tests and tags gone, loops, counts, tolerances, time limits, inputs.
3. **One reading call** is given each such requirement's text and both benches, and answers "as strong", "narrower" with a quote from each, or "cannot tell". A quote
   that is not in its file voids the answer.
4. The bench's writer is told once which checks it narrowed. It may restore them or leave them; a changed bench is then read once more. The run is never stopped.

The version a requirement is held against moves on only when the new one was read as strong, so two small steps down are still seen as one. The verdicts are in
``state.json`` there; ``flow/requirement_words.py`` turns "narrower" and "cannot tell" into "partly checked". Without the private prompts (the pinned knowledge commit
does not hold them yet) nothing is read, and the requirements are recorded as not checked for narrowing, never as strong."""

from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Callable

from agent.core.prompts import load as _p
from flow import requirement_words as rw
from flow import traceability as tr

READER, TOLD = "graph/bench_change/reader_system", "graph/bench_change/told"
PROMPTS = (READER, TOLD)
STRONG, NARROWER, CANNOT, UNREAD = "as strong", "narrower", "cannot tell", rw.NOT_COMPARED
#: both benches together, in characters; longer ones are not read
MOST_CHARS = 260_000
#: vectors and tables beside the bench: a change in one concerns every requirement
DATA = (".hex", ".mem", ".csv", ".dat")


def folder(rt: Any) -> Path:
    return Path(rt.run_dir) / rw.CHANGES[0]


def load(rt: Any) -> dict[str, Any]:
    return rw._json(folder(rt) / rw.CHANGES[1]) or {"last_ran": None, "held": {}, "requirements": {}, "told": [], "calls": 0, "tokens": 0}


def _save(rt: Any, st: dict) -> None:
    folder(rt).mkdir(parents=True, exist_ok=True)
    (folder(rt) / rw.CHANGES[1]).write_text(json.dumps(st, indent=1) + "\n")


def _log(rt: Any, event: str, **kw: Any) -> None:
    from agent.graph.run import log_routing_event
    log_routing_event(rt, event, **kw)


def bench_files(tests: Path) -> dict[str, str]:
    """The simulation bench: what is in ``tests/``, without the board's tests and the second reader's own."""
    return {p.name: p.read_text(errors="replace") for p in sorted(Path(tests).glob("*")) if p.is_file() and p.suffix in (".py", *DATA)
            and not p.stem.endswith("_hw") and not p.name.startswith(("test_judge_", "judge_")) and p.name != "__init__.py"}


def _sha(x: Any) -> str:
    return hashlib.sha256((x if isinstance(x, str) else json.dumps(x, sort_keys=True)).encode()).hexdigest()


# ---- a bench, requirement by requirement -----------------------------------------------------------------------------------------------

class Bench:
    """The tests that name each requirement, each with everything of the bench it uses. Comments and docstrings are not part of a check."""

    def __init__(self, files: dict[str, str]):
        self.files = files
        self.defs: dict[tuple[str, str], ast.AST] = {}                   # (file, top-level name) -> its definition
        self.uses: dict[str, dict[str, tuple[str, str]]] = {}            # file -> the names it imports from the bench's other files
        self.tests: dict[str, tuple[str, str, list[str]]] = {}           # module.test -> (file, name, requirement ids)
        self.run: list[tuple[str, str]] = []                             # what starts the simulation: seeds, parameters, limits
        self.unread: list[str] = []
        self.loose: dict[str, list[tuple[str, str]]] = {}                # file -> its statements outside any definition: a table filled in a loop
        stars: list[tuple[str, str]] = []
        for name, src in files.items():
            if not name.endswith(".py"):
                continue
            try:
                tree = ast.parse(src)
            except SyntaxError:
                self.unread.append(name)
                continue
            for n in ast.walk(tree):
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and ast.get_docstring(n) is not None:
                    n.body = n.body[1:] or [ast.Pass()]
            stem = Path(name).stem
            for at, n in enumerate(tree.body):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    self.defs[(name, n.name)] = n
                elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                    for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                        for x in ast.walk(t):
                            if isinstance(x, ast.Name):
                                self.defs[(name, x.id)] = n
                elif isinstance(n, ast.ImportFrom) and n.module and f"{n.module.split('.')[-1]}.py" in files:
                    other = f"{n.module.split('.')[-1]}.py"
                    self.uses.setdefault(name, {}).update({a.asname or a.name: (other, a.name) for a in n.names if a.name != "*"})
                    stars += [(name, other) for a in n.names if a.name == "*"]
                elif isinstance(n, ast.Import):
                    for a in n.names:
                        if f"{a.name.split('.')[-1]}.py" in files:
                            self.uses.setdefault(name, {})[a.asname or a.name] = (f"{a.name.split('.')[-1]}.py", "*")
                elif not isinstance(n, (ast.ImportFrom, ast.Pass)):
                    key = (name, f"module statement {at}")
                    self.defs[key] = n
                    self.loose.setdefault(name, []).append(key)
            if name.endswith("_rtl.py"):
                self.run += [(name, k) for f, k in self.defs if f == name]
        for name, other in stars * 3:                                    # three deep: a star import of a star import
            got = {n: (f, n) for f, n in list(self.defs) if f == other and not n.startswith("module statement")} | self.uses.get(other, {})
            self.uses[name] = got | self.uses.get(name, {})
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as t:                                  # the matrix's own reader of tags, on this version of the files
            for name, src in files.items():
                (Path(t) / name).write_text(src)
            for a in tr.bench_artefacts(Path(t), [Path(n).stem for n in files if n.endswith(".py")], set()):
                if a["kind"] == "test":
                    self.tests[a["name"]] = (f"{a['name'].split('.')[0]}.py", a["name"].split(".", 1)[1], list(a["cites"]))

    def ids(self) -> list[str]:
        return list(dict.fromkeys(i for _, _, ids in self.tests.values() for i in ids))

    def of(self, rid: str) -> list[str]:
        return [t for t, (_, _, ids) in self.tests.items() if rid in ids]

    def reach(self, tests: list[str]) -> dict[tuple[str, str], ast.AST]:
        """The definitions that ``tests`` use, directly or through others, and what starts the simulation."""
        todo, out = [self.tests[t][:2] for t in tests] + (self.run if tests else []), {}
        while todo:
            key = todo.pop()
            if key in out or key not in self.defs:
                continue
            out[key] = node = self.defs[key]
            todo += self.loose.get(key[0], [])
            for x in ast.walk(node):
                name = x.id if isinstance(x, ast.Name) else None
                if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and (via := self.uses.get(key[0], {}).get(x.value.id)) and via[1] == "*":
                    todo.append((via[0], x.attr))
                if name:
                    todo.append(self.uses.get(key[0], {}).get(name, (key[0], name)))
        return out

    def checks(self, rid: str) -> str:
        """A hash of all that this bench does for one requirement."""
        used = self.reach(self.of(rid))
        return _sha([[f, n, ast.dump(d)] for (f, n), d in sorted(used.items(), key=lambda kv: kv[0])] + [self.unread]
                    + [[n, s] for n, s in sorted(self.files.items()) if not n.endswith(".py")])


# ---- what got smaller or wider, by code ------------------------------------------------------------------------------------------------

def _number(n: ast.AST) -> float | None:
    try:
        v = ast.literal_eval(n)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Mult, ast.Add, ast.Sub)) and (a := _number(n.left)) is not None and (b := _number(n.right)) is not None:
            return a * b if isinstance(n.op, ast.Mult) else a + b if isinstance(n.op, ast.Add) else a - b
        return None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _sizes(node: ast.AST) -> dict[str, list[float]]:
    """Every number of a definition that sets how much is checked, under the words it stands in."""
    out: dict[str, list[float]] = {}

    def put(key: str, v: float | None) -> None:
        if v is not None:
            out.setdefault(key, []).append(v)

    def size(x: ast.AST) -> float | None:
        if isinstance(x, (ast.List, ast.Tuple, ast.Set)):
            return len(x.elts)
        if isinstance(x, ast.Constant) and isinstance(x.value, (str, bytes)):
            return len(x.value)
        return None
    for x in ast.walk(node):
        if isinstance(x, ast.Assert):
            out["asserts"] = [out.get("asserts", [0])[0] + 1]
        elif isinstance(x, ast.Compare) and len(x.ops) == 1:
            left, right, op = x.left, x.comparators[0], type(x.ops[0]).__name__
            for a, b in ((left, right), (right, left)):
                if _number(b) is not None and _number(a) is None:
                    put(f"compared {op}: {re.sub(r'[0-9]+', '#', ast.unparse(a))[:60]}", _number(b))
        elif isinstance(x, ast.Call):
            f = ast.unparse(x.func)[:40]
            for i, a in enumerate(x.args):
                put(f"{f}() argument {i + 1}", _number(a) if _number(a) is not None else size(a))
            for k in x.keywords:
                put(f"{f}() {k.arg}", _number(k.value) if _number(k.value) is not None else size(k.value))
        elif isinstance(x, (ast.Assign, ast.AnnAssign)) and x.value is not None:
            t = ast.unparse(x.targets[0] if isinstance(x, ast.Assign) else x.target)[:40]
            put(t, _number(x.value) if _number(x.value) is not None else size(x.value))
        elif isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)):
            named = x.args.args[len(x.args.args) - len(x.args.defaults):]
            for a, d in [*zip(named, x.args.defaults), *[(a, d) for a, d in zip(x.args.kwonlyargs, x.args.kw_defaults) if d is not None]]:
                put(f"{a.arg} by default", _number(d))
    return out


def differences(old: Bench, new: Bench, rid: str, most: int = 14) -> list[str]:
    """What code sees for one requirement: tests gone, tags moved, numbers and lengths that are not what they were."""
    was, now = old.of(rid), new.of(rid)
    out = [f"{t}: the test is gone" if t not in new.tests else f"{t}: no longer tagged with it" for t in was if t not in now]
    out += [f"{t}: now tagged with it" for t in now if t not in was]
    a, b = old.reach(was), new.reach(now)
    for key in sorted(a):
        if key not in b or ast.dump(a[key]) == ast.dump(b[key]):
            continue
        x, y = _sizes(a[key]), _sizes(b[key])
        for k in x:
            if sorted(x[k]) != sorted(y.get(k, [])):
                show = lambda v: ", ".join(f"{n:g}" for n in v[:5]) or "none"            # noqa: E731
                out.append(f"{key[1]}: {k}: {show(x[k])} -> {show(y.get(k, []))}")
    return out[:most] + ([f"and {len(out) - most} more"] if len(out) > most else [])


# ---- the reading call ------------------------------------------------------------------------------------------------------------------

def _flat(s: Any) -> str:
    return " ".join(str(s).split())


def question(old: Bench, new: Bench, rids: list[str], texts: dict[str, str]) -> str:
    """What the reader is given."""
    out = ["# THE REQUIREMENTS\n"]
    for r in rids:
        seen = differences(old, new, r)
        out.append(f"{r}: {texts.get(r) or '(its text is not in spec.yaml)'}\n   tests before: {', '.join(old.of(r)) or 'none'}\n   tests now: {', '.join(new.of(r)) or 'none'}"
                   + (f"\n   numbers that changed: {'; '.join(seen)}" if seen else ""))
    for head, b, other in (("THE BENCH BEFORE", old, new), ("THE BENCH NOW", new, old)):
        out.append(f"\n# {head}\n")
        out += [f"### {n}\n" + ("(the same in both)\n" if b is new and other.files.get(n) == src else src) for n, src in b.files.items()]
    return "\n".join(out)


def answers(text: str, old: Bench, new: Bench, rids: list[str]) -> dict[str, dict[str, str]]:
    """``{requirement: {verdict, why, before, now}}``; an answer that is missing, unknown or rests on a quote that is not in its file is :data:`UNREAD`."""
    blocks = re.findall(r"```(?:json)?\s*\n(.*?)\n\s*```", text, re.S)
    try:
        rows = json.loads(max(blocks, key=len) if blocks else text)["answers"]
        got = {str(x["id"]): x for x in rows}
    except (ValueError, KeyError, TypeError):
        return {r: {"verdict": UNREAD, "why": "the reader's answer could not be read"} for r in rids}
    a, b = _flat("\n".join(old.files.values())), _flat("\n".join(new.files.values()))
    out = {}
    for r in rids:
        x = got.get(r) or {}
        v, q, p = str(x.get("answer") or "").strip().lower(), _flat(x.get("before") or ""), _flat(x.get("now") or "")
        if v == STRONG or v == CANNOT:
            out[r] = {"verdict": v, "why": _flat(x.get("why") or "")[:300]}
        elif v != NARROWER:
            out[r] = {"verdict": UNREAD, "why": "the reader gave no answer for it"}
        elif len(q) < 4 or len(p) < 4 or q not in a or p not in b:
            out[r] = {"verdict": UNREAD, "why": "the reader's quote is not in the bench, so its answer does not count"}
        else:
            out[r] = {"verdict": v, "why": f"before `{q[:160]}`, now `{p[:160]}`: {_flat(x.get('why') or '')[:300]}", "before": q, "now": p}
    return out


# ---- the two steps of a run ------------------------------------------------------------------------------------------------------------

def _texts(rt: Any, spec: dict | None = None) -> dict[str, str]:
    import yaml
    if spec is None:
        f = Path(rt.design) / "spec.yaml"
        spec = (yaml.safe_load(f.read_text()) if f.is_file() else None) or {}
    return {str(r.get("id")): str(r.get("text") or "") for r in spec.get("requirements") or [] if isinstance(r, dict)}


def _new_words(rt: Any, st: dict, texts: dict[str, str]) -> None:
    """A requirement whose text has changed is another requirement: the bench is held against itself as it is now, and what was said of the old one goes."""
    files, new = bench_files(Path(rt.design) / "tests"), []
    for rid in list(st["held"]):
        if texts and st.get("texts", {}).get(rid) not in (None, _sha(texts.get(rid, ""))):
            st["requirements"].pop(rid, None)
            st["texts"][rid] = _sha(texts.get(rid, ""))
            new.append(rid)
    if new:
        key = _keep(rt, files)
        st["held"].update({rid: key for rid in new})


def _keep(rt: Any, files: dict[str, str]) -> str:
    key = _sha(files)[:16]
    for n, src in files.items():
        p = folder(rt) / "versions" / key / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(src)
    return key


def ran(rt: Any) -> None:
    """The gate has simulated the bench as it is now: keep it. A requirement seen for the first time is held against this version. Never raises."""
    try:
        files = bench_files(Path(rt.design) / "tests")
        if not files:
            return
        st, key = load(rt), _keep(rt, files)
        st["last_ran"] = key
        said = _texts(rt)
        for rid in Bench(files).ids():
            if rid not in st["held"]:
                st["held"][rid] = key
                st.setdefault("texts", {})[rid] = _sha(said[rid]) if rid in said else None
        _save(rt, st)
    except Exception as e:                                    # noqa: BLE001 (a record must never stop the run)
        _log(rt, "bench_change_error", error=f"{type(e).__name__}: {e}"[:300])


def _version(rt: Any, key: str) -> Bench:
    return Bench({p.name: p.read_text() for p in sorted((folder(rt) / "versions" / key).glob("*"))})


def _read(rt: Any, st: dict, old: Bench, new: Bench, rids: list[str], texts: dict[str, str]) -> dict[str, dict[str, str]]:
    from agent.core.prompts import PromptUnavailable
    from agent.graph import fault_step
    try:
        system = [_p(n) for n in PROMPTS][0]
        ask = question(old, new, rids, texts)
        if len(ask) > MOST_CHARS:
            return {r: {"verdict": UNREAD, "why": "the two benches are too long to read"} for r in rids}
        st["calls"] += 1
        used = {"tokens": 0}
        tag = f"bench_change_{st['calls']}"
        text = fault_step.call(rt, system, ask, tag, used)
        st["tokens"] += used["tokens"]
        fault_step._write(folder(rt) / "answers" / f"{tag}.txt", text)
        return answers(text, old, new, rids)
    except PromptUnavailable:
        why = "the pinned knowledge commit does not hold the reader's prompt yet"
    except (fault_step.NoAnswer, fault_step.Limit) as e:
        why = str(e)[:200]
    return {r: {"verdict": UNREAD, "why": why, "again": True} for r in rids}              # no reading took place: the next visit asks again


def _pass(rt: Any, st: dict, texts: dict[str, str]) -> list[str]:
    """Bring the state up to the bench as it is now; the requirements that are narrower by a verdict of this pass."""
    files = bench_files(Path(rt.design) / "tests")
    new, todo = Bench(files), {}
    for rid, held in st["held"].items():
        old, had = _version(rt, held), st["requirements"].get(rid)
        now = new.checks(rid)
        if old.checks(rid) == now:                            # as it was, or restored
            st["requirements"].pop(rid, None)
        elif not new.of(rid):
            st["requirements"][rid] = {"verdict": NARROWER, "why": f"no test names it any more ({', '.join(old.of(rid))} did)", "checks": now}
        elif not had or had.get("checks") != now or had.get("again"):
            todo.setdefault(held, []).append(rid)
    fresh = []
    for held, rids in todo.items():
        old = _version(rt, held)
        for rid, got in _read(rt, st, old, new, rids, texts).items():
            if got["verdict"] == STRONG:
                st["requirements"].pop(rid, None)
                st["moved"] = sorted({*st.get("moved", []), rid})
            else:
                st["requirements"][rid] = {**got, "checks": new.checks(rid), "seen_by_code": differences(old, new, rid)}
                fresh += [rid] if got["verdict"] == NARROWER else []
    if st.get("moved"):                                       # read as strong: the next change is held against this version
        key = _keep(rt, files)
        for rid in st.pop("moved"):
            st["held"][rid] = key
    if todo:
        verdicts = [v["verdict"] for v in st["requirements"].values()]
        _log(rt, "bench_change", read=sum(map(len, todo.values())), **{k.replace(" ", "_"): verdicts.count(k) for k in (NARROWER, CANNOT, UNREAD)})
    return fresh


def _changed(rt: Any, st: dict) -> list[str]:
    """The requirements whose checks are not those they are held against; all of them when even that cannot be read."""
    try:
        new = Bench(bench_files(Path(rt.design) / "tests"))
        return [rid for rid, held in st["held"].items() if _version(rt, held).checks(rid) != new.checks(rid)]
    except Exception:                                         # noqa: BLE001
        return list(st["held"])


def compare(rt: Any, spec: dict, tell: Callable[[list[str]], Any] | None = None) -> None:
    """After the roles of a stage-2 visit. ``tell(lines)`` gives the bench's writer one message; None when it did not work in this visit. Never raises."""
    from agent.graph.llm import BudgetExceeded
    try:
        st = load(rt)
        files = bench_files(Path(rt.design) / "tests")
        if not st["last_ran"] or not files:
            return
        texts = _texts(rt, spec)
        _new_words(rt, st, texts)
        fresh = [r for r in _pass(rt, st, texts) if r not in st["told"]]
        _save(rt, st)
        if not fresh or tell is None:
            return
        st["told"] += fresh
        _save(rt, st)
        tell([_flat(_p(TOLD)), *[f"{r} ({texts.get(r, '')}): {st['requirements'][r]['why']}" for r in fresh]])
        if _sha(bench_files(Path(rt.design) / "tests")) != _sha(files):
            _pass(rt, st, texts)
            _save(rt, st)
    except BudgetExceeded:
        raise
    except Exception as e:                                    # noqa: BLE001 (it changes what is said, never what stops a run)
        _log(rt, "bench_change_error", error=f"{type(e).__name__}: {e}"[:300])
        try:                                                  # nothing was compared, and the report says so
            st = load(rt)
            changed = _changed(rt, st)
            for rid in changed:
                st["requirements"].setdefault(rid, {"verdict": UNREAD, "why": "the comparison of the two benches failed", "again": True})
            _save(rt, st)
        except Exception:                                     # noqa: BLE001
            pass
