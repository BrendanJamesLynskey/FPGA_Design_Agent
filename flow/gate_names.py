"""Every gate a build is judged on, as ``stage:gate``, read from the code that judges it (brief 493).

A test plan may prove a requirement by analysis, which means by one of these gates. A name that no gate has can never pass, so it is refused when the plan is written, and
the names that exist are given. The list is never copied: for a board Quartus builds it is the back end's own mapping (``flow/quartus/gates.py``), and for a board Vivado
builds it is read from the source of ``flow/gates.py`` (the dictionaries its ``evaluate`` fills for each stage, in the functions it hands them to as well), so a gate that is
added or renamed there is known here at once. A design may lack a gate's subject (an ILA, a transceiver, a security request): the name still exists.
"""

from __future__ import annotations

import ast
from functools import lru_cache
from pathlib import Path

FLOW = Path(__file__).resolve().parent


def _functions(tree: ast.Module) -> dict[str, ast.FunctionDef]:
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


def _text(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _imported(fn: ast.FunctionDef) -> list[str]:
    """The flow modules a helper imports (``from flow import gt_gates``)."""
    return [a.name for n in ast.walk(fn) if isinstance(n, ast.ImportFrom) and n.module == "flow" for a in n.names]


def _evaluator_keys(module: str) -> set[str]:
    """The gates a module's ``evaluate`` returns in ``gates``: the keys written to ``gates[...]``, and the keys of the dictionary it is built from. A key made from a
    list of the module's (``f"security_{k}"``) is taken from the other assignments, which name each one."""
    tree = ast.parse((FLOW / f"{module}.py").read_text())
    fn = _functions(tree)["evaluate"]
    out = {k for n in ast.walk(fn) if isinstance(n, ast.Assign) for t in n.targets
           if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "gates" and (k := _text(t.slice))}
    for n in ast.walk(fn):                                      # r["gates"] = {k: v["ok"] for k, v in res.items() ...}: the keys of res
        if not (isinstance(n, ast.Assign) and isinstance(n.value, ast.DictComp) and any(isinstance(t, ast.Subscript) and _text(t.slice) == "gates" for t in n.targets)):
            continue
        source = {x.id for x in ast.walk(n.value.generators[0].iter) if isinstance(x, ast.Name)}
        for a in ast.walk(fn):
            if isinstance(a, ast.Assign) and isinstance(a.value, ast.Dict) and any(isinstance(t, ast.Name) and t.id in source for t in a.targets):
                out |= {k for x in a.value.keys if (k := _text(x))}
    return out


def _filled(fn: ast.FunctionDef, var: str, fns: dict[str, ast.FunctionDef], given: dict[str, str]) -> set[str]:
    """The keys ``fn`` puts in the dictionary ``var``, itself or through a function it passes it to. ``given``: the text arguments ``fn`` was called with."""
    out: set[str] = set()
    for n in ast.walk(fn):
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            for t in n.targets if isinstance(n, ast.Assign) else [n.target]:
                if isinstance(t, ast.Name) and t.id == var and isinstance(n.value, ast.Dict):
                    out |= {k for x in n.value.keys if (k := _text(x))}
                if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == var:
                    k = _text(t.slice) or (given.get(t.slice.id) if isinstance(t.slice, ast.Name) else None)
                    if k is None:
                        raise ValueError(f"flow/gates.py line {n.lineno}: the name of this gate cannot be read")
                    out.add(k)
        if not isinstance(n, ast.Call):
            continue
        if isinstance(n.func, ast.Attribute) and n.func.attr == "update" and isinstance(n.func.value, ast.Name) and n.func.value.id == var:
            for m in _imported(fn):
                out |= _evaluator_keys(m)
        elif isinstance(n.func, ast.Name) and n.func.id in fns:
            callee = fns[n.func.id]
            names = [a.arg for a in callee.args.args]
            for i, a in enumerate(n.args[:len(names)]):
                if isinstance(a, ast.Name) and a.id == var:
                    out |= _filled(callee, names[i], fns, {p: t for p, x in zip(names, n.args) if (t := _text(x))})
    return out


@lru_cache(maxsize=1)
def vivado_gates() -> tuple[str, ...]:
    """Every ``stage:gate`` ``flow/gates.py`` can give, in the order of its stages."""
    fns = _functions(ast.parse((FLOW / "gates.py").read_text()))
    ev = fns["evaluate"]
    out: dict[str, set[str]] = {}
    for n in ast.walk(ev):
        if not (isinstance(n, ast.Assign) and isinstance(n.value, ast.Dict)):
            continue
        for t in n.targets:
            stage = _text(t.slice) if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "stages" else None
            for k, v in zip(n.value.keys, n.value.values) if stage else ():
                if _text(k) == "gates":
                    got = {x for y in v.keys if (x := _text(y))} if isinstance(v, ast.Dict) else _filled(ev, v.id, fns, {}) if isinstance(v, ast.Name) else set()
                    out.setdefault(stage, set()).update(got)
    if not all(out.get(s) for s in ("rtl", "post_synth", "post_place", "post_route", "bitstream")):
        raise ValueError("flow/gates.py: a stage has no gate that can be read")
    return tuple(f"{s}:{g}" for s, gs in out.items() for g in sorted(gs))


@lru_cache(maxsize=1)
def quartus_gates() -> tuple[str, ...]:
    """The Quartus back end's own mapping, and the gate the agent's tools add to each of its stages (``CURRENT_GATE``: the reports are of the current files). ``rtl`` is left
    out, because a full build has no such stage."""
    from flow.quartus.gates import MAPPING
    names = [f"{m['stage']}:{m['quartus']}" for m in MAPPING if m["quartus"] and m["stage"] != "rtl"]
    tools = ast.parse((FLOW.parent / "agent" / "core" / "tools.py").read_text())
    current = [k for n in tools.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name) and t.id == "CURRENT_GATE" and (k := _text(n.value))]
    return tuple(dict.fromkeys([*names, *(f"{s}:{c}" for c in current for s in dict.fromkeys(n.split(":")[0] for n in names))]))


def gates_of(board: str | None) -> tuple[str, ...]:
    """The gates of the flow that builds ``board``. A board that is not known here is not guessed at: every name either flow has is then a name that exists."""
    from flow.vendor import ROOT, vendor_for_board
    if not board or not (ROOT / "boards" / str(board) / "board.yaml").is_file():
        return tuple(dict.fromkeys(vivado_gates() + quartus_gates()))
    return quartus_gates() if vendor_for_board(board) == "quartus" else vivado_gates()


def exists(ref: str, names: tuple[str, ...] | list[str]) -> bool:
    """``post_route:setup`` or ``setup``; a stage that is named must be the gate's."""
    return ref in names or (":" not in ref and ref in {n.split(":", 1)[1] for n in names})


def refusal(ref: str, names: tuple[str, ...] | list[str]) -> str:
    """Why an analysis proof that names ``ref`` is refused, with the names that exist."""
    import difflib
    bare = ref.rpartition(":")[2]
    at = [n for n in names if n.split(":", 1)[1] == bare]
    close = at or difflib.get_close_matches(ref, names, n=1, cutoff=0.8)
    return (f"analysis:{ref}: this board's build has no such gate, so the proof could never pass. " + (f"Did you mean {close[0]}? " if close else "")
            + f"Name the gate that judges the requirement, or prove it by simulation if none does. The gates: {', '.join(names)}")
