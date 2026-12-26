"""``--hier on`` (brief 382): the graph's side of hierarchical design and verification. The contracts, the packets and the monitors are
``flow/contracts.py``; this file runs the block-bench author, the block gate and the routing of a broken contract. Nothing here runs when the
switch is off. docs/hier_method.md."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from typing import Any

import yaml

from agent.core import cut
from agent.core.prompts import load as _p
from flow import contracts

ROLE = "blocktests"
BENCH_DIR = "blocktests"                                     # outside tests/: the Verifier neither reads nor replaces the block benches
PACKET = "build/hier/block_packet.yaml"
CURRENT = "build/hier/current_block"
BENCH_RECORD = "build/hier/bench_packets.json"
BLOCK_RESULTS = "build/hier/block_results.json"
MONITOR_LOG = "build/hier/monitor_log.jsonl"
PROMPTS = ("graph/hier/architect_note", "graph/hier/rtl_note", "graph/hier/prompt_blocktests", "graph/hier/integration_note")
#: turns added to stage 2's cap for each block, so that the block authors do not spend the other roles' turns
TURNS_PER_BLOCK = 5
BLOCK_SIM_CAP_S = 300
SEEDS = (1, 2)


def on(cfg: Any) -> bool:
    return getattr(cfg, "hier", "off") == "on"


def refusals(cfg: Any) -> list[str]:
    """Why a run cannot start with ``--hier on`` (empty: it can)."""
    if not on(cfg):
        return []
    why = []
    if tuple(cfg.services) != ("req", "design", "verif"):
        why.append("--hier on needs all three services (it designs and verifies block by block)")
    if cfg.hdl != "sv":
        why.append("--hier on supports SystemVerilog only (the contract monitors are Verilog)")
    if getattr(cfg, "concurrency", "off") != "off":
        why.append("--hier on cannot run with --concurrency on (its lanes are not per block)")
    try:
        for name in PROMPTS:
            _p(name)
    except Exception as e:                                   # noqa: BLE001
        why.append(f"--hier on needs its private prompts: {e}")
    return why


def mark(design) -> None:
    f = design / contracts.MARKER
    if not f.is_file():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("1\n")


def _read_json(path) -> dict:
    try:
        d = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _data(design) -> tuple[dict, dict]:
    spec = yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else {}
    return contracts.load(design), spec or {}


def _blocks(data: dict) -> list[str]:
    return [b["name"] for b in data.get("blocks") or []]


def bench_of(design, block: str):
    return design / BENCH_DIR / f"{block}_bench.py"


def stage2_limits(design, limits: dict) -> dict:
    n = len(_blocks(contracts.load(design)))
    return {**limits, "turns": limits["turns"] + TURNS_PER_BLOCK * n} if "turns" in limits else limits


# ---- prompts ----------------------------------------------------------------------------------------------------------------------

def architect_note(design) -> str:
    return _p("graph/hier/architect_note")


def rtl_note(design) -> str:
    return _p("graph/hier/rtl_note")


def integration_note(design) -> str:
    data, spec = _data(design)
    return _p("graph/hier/integration_note") + "\n" + contracts.integration_packet(data, spec)


# ---- the block-bench author -------------------------------------------------------------------------------------------------------

def bench_turn(rt: Any, state: dict, extra: str = "") -> list[str]:
    """One call of the block-bench author per block that needs one: no bench yet, a failure that is the bench's, or a contract (or requirement
    text) that changed since the bench was written. Before the Designer, one block after another. Returns the blocks written."""
    from agent.graph import run as gr
    design = rt.design
    data, spec = _data(design)
    record = _read_json(design / BENCH_RECORD)
    reasons = list((state.get("owners") or {}).get(ROLE) or [])
    done = []
    for block in _blocks(data):
        packet = contracts.block_packet(data, spec, block)
        digest = hashlib.sha256(packet.encode()).hexdigest()
        own = [r for r in reasons if r.startswith(f"[block {block}]")]
        have = bench_of(design, block).is_file()
        if have and not own and record.get(block) == digest:
            continue
        (design / PACKET).parent.mkdir(parents=True, exist_ok=True)
        (design / PACKET).write_text(packet)
        (design / CURRENT).write_text(block)
        note = gr.repair_note(ROLE, own, rt) if have and own else ""
        rt.route_reasons = own or None
        gr.run_writing_role(rt, ROLE, _p("graph/hier/prompt_blocktests").format(block=block) + note + extra, (), have)
        if bench_of(design, block).is_file():
            record[block] = digest
            (design / BENCH_RECORD).write_text(json.dumps(record, indent=1))
            done.append(block)
    return done


def role_files(design, previous: bool) -> list[str]:
    """What the block-bench author's first prompt carries: the packet, and on a repair its own bench."""
    block = (design / CURRENT).read_text().strip()
    return [PACKET] + ([f"{BENCH_DIR}/{block}_bench.py"] if previous else [])


# ---- the block gate ---------------------------------------------------------------------------------------------------------------

def clear_monitor_log(design) -> None:
    (design / MONITOR_LOG).unlink(missing_ok=True)


def monitor_violations(design) -> list[dict]:
    """The distinct violations (and monitors that did not attach) of the simulations since :func:`clear_monitor_log`, with their owners."""
    f = design / MONITOR_LOG
    if not f.is_file():
        return []
    data = contracts.load(design)
    out: dict[tuple, dict] = {}
    for line in f.read_text().splitlines():
        rec = json.loads(line)
        for v in rec.get("violations") or []:
            role, block = contracts.owner_of(data, v)
            out[tuple(v.values())] = {**v, "owner": role, "block": block, "why": contracts.describe(v)}
    return list(out.values())


_RUNNER = """# generated by agent/graph/hier.py; do not edit
import sys
from pathlib import Path

ROOT = Path({root!r})
sys.path.insert(0, str(ROOT))
from flow import cocotb_run  # noqa: E402

DESIGN = ROOT / {design!r}


def test_block():
    for seed in {seeds!r}:
        cocotb_run.run({name!r}, {module!r}, [DESIGN / f for f in {sources!r}], {bench!r}, DESIGN / "blocktests", seed=seed,
                       build_root=DESIGN / "build" / "hier" / "sim")
"""


def run_block(rt: Any, data: dict, block: str) -> dict:
    """Simulate one block alone under Icarus with its bench and the monitors of its own interfaces."""
    from agent.core import cocotb_lint
    from agent.core.tools import first_failure
    from flow import sources
    design, root = rt.design, rt.session.root
    bench = bench_of(design, block)
    if not bench.is_file():
        return _failed(block, "bench", "there is no bench for this block")
    found = cocotb_lint.unbounded_waits(bench)
    if found:
        return _failed(block, "bench", cocotb_lint.refusal_text(found, design))
    if cocotb_lint.no_assertion_bench(bench):
        return _failed(block, "bench", "the bench asserts nothing, so it passes whatever the block does")
    b = next(x for x in data["blocks"] if x["name"] == block)
    work = design / "build" / "hier" / "run" / block
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    rel = design.relative_to(root)
    test = work / f"test_{block}_block_rtl.py"
    test.write_text(_RUNNER.format(root=str(root), design=str(rel), seeds=SEEDS, name=f"block_{block}", module=b["module"],
                                   sources=[str(p.relative_to(design)) for p in sources.design_rtl(design)], bench=f"{block}_bench"))
    clear_monitor_log(design)
    argv = [sys_python(), str(root / "flow" / "sim_watchdog.py"), "--limit", str(BLOCK_SIM_CAP_S), "--stall", str(BLOCK_SIM_CAP_S),
            "--root", str(root), "--progress", str(work / "progress.json"), "--",
            sys_python(), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", str(test.relative_to(root))]
    r = rt.session.runner.run("simulate", argv, root, {"SIM": "icarus"}, timeout=BLOCK_SIM_CAP_S + 90)
    text = (r.stdout or "") + (r.stderr or "")
    broke = [{**v, "why": contracts.describe(v), "owner": contracts.owner_of(data, v, under_test=block)[0]} for v in monitor_violations(design)]
    if r.returncode == 0 and not broke:
        return {"ok": True, "block": block}
    if broke:
        # the block's own broken rule first: a bench that also drives badly is told once the block is right
        role = "rtl" if any(v["owner"] == "rtl" for v in broke) else "bench"
        return _failed(block, role, "; ".join(v["why"] + (" (driven by the block)" if v["owner"] == "rtl" else " (driven by the bench)") for v in broke),
                       text, [f"{v['iface']}:{v['rule']}:{v['signal']}" for v in broke])
    ff = first_failure(text)
    why = f"{ff['test']}: " + " | ".join(ff.get("message", [])) if ff else "the block test did not finish"
    return _failed(block, _bench_or_rtl(block, text), why, text, [why[:120]])


def _bench_or_rtl(block: str, text: str) -> str:
    """An assertion or a simulator build error is the RTL's first; any other Python exception raised in the bench is the bench's."""
    if re.search(rf"{block}_bench\.py:\d+: (?!AssertionError)\w*(Error|Exception)\b", text) or re.search(r"ModuleNotFoundError|SyntaxError", text):
        return "bench"
    return "rtl"


def _failed(block: str, owner: str, why: str, text: str = "", tags: list[str] | None = None) -> dict:
    return {"ok": False, "block": block, "owner": owner, "why": cut.clip(why, cut.LOG_CHARS), "log": cut.log(text), "tags": tags or [why[:120]]}


def sys_python() -> str:
    from agent.core.tools import PY
    return PY


def block_gate(rt: Any) -> dict:
    """Every block alone. A block that passed with the same contract, requirements, bench and sources is not run again."""
    design = rt.design
    data, spec = _data(design)
    cache = _read_json(design / BLOCK_RESULTS)
    from flow import sources
    listed = {f for b in data["blocks"] for f in b["files"]}
    shared = [p for p in sources.design_rtl(design) if str(p.relative_to(design)) not in listed]      # in no block: every block's
    results, ran = {}, []
    for block in _blocks(data):
        h = hashlib.sha256(contracts.block_key(design, data, spec, block, bench_of(design, block)).encode())
        for p in shared:
            h.update(p.read_bytes())
        key = h.hexdigest()
        if cache.get(block) == key:
            results[block] = {"ok": True, "block": block, "cached": True}
            continue
        res = run_block(rt, data, block)
        ran.append(block)
        results[block] = res
        cache.pop(block, None)
        if res["ok"]:
            cache[block] = key
    (design / BLOCK_RESULTS).parent.mkdir(parents=True, exist_ok=True)
    (design / BLOCK_RESULTS).write_text(json.dumps(cache, indent=1))
    clear_monitor_log(design)
    return {"ok": all(r["ok"] for r in results.values()), "blocks": results, "ran": ran}


# ---- routing ----------------------------------------------------------------------------------------------------------------------

def stage2_owners(ev: dict, repeat: int = 0, events: list | None = None) -> tuple[dict[str, list[str]], str]:
    """``repair.stage2_owners``, except that a failed block or a broken contract names its own owner in place of the whole-design bench's."""
    from agent.graph import repair
    blocks = ev.get("blocks") or {}
    bad = [r for r in (blocks.get("blocks") or {}).values() if not r["ok"]]
    broke = ev.get("contract_violations") or []
    if not bad and not broke:
        return repair.stage2_owners(ev, repeat=repeat, events=events)
    others = [x for x in ev.get("other_fails") or [] if not x[3]]
    plan = [("tests", "verification", f, False) for f in repair.verif_failures(ev.get("verif"), "V3") if f.startswith(("V0 ", "V1 "))]     # brief 411: no simulation decides these
    rest = {**ev, "other_fails": others + plan, "simulate": {"ok": True}, "verif": {"reached": ev.get("verif_level") or "V3"}, "spec_test": {}, "regrade": {}}
    owners, sig = repair.stage2_owners(rest, repeat=repeat, events=events)
    if sig == "rtl:other" and not others:
        owners, sig = {}, ""
    tags = [t for t in sig.split("|") if t]

    def add(role: str, text: str, tag: str) -> None:
        owners.setdefault(role, []).append(text)
        tags.append(f"{role}:{tag}")

    for r in bad:
        role = "rtl" if r["owner"] == "rtl" else ROLE
        head = f"[block {r['block']}] " + ("fails its own tests" if role == "rtl" else "bench of this block is at fault") + f": {r['why']}"
        add(role, head + "\n" + r["log"], f"block:{r['block']}:{'|'.join(r['tags'])}"[:200])
        if role == "rtl" and repeat >= 1:                    # the same failure twice: the bench's author is asked to read its contract again
            add(ROLE, f"[block {r['block']}] the block still fails after a repair; check the bench against the contract: {r['why']}", f"repeat:{r['block']}")
    for v in broke:
        where = f"block {v['block']}" if v["block"] else "the top-level wiring"
        role = "tests" if v["owner"] == "tests" else "rtl"
        add(role, f"[interface contract] {v['why']}; owner: {where if role == 'rtl' else 'the whole-design bench, which drives that signal'}",
            f"contract:{v['iface']}:{v['rule']}:{v['signal']}")
    return owners, "|".join(sorted(set(tags)))


def gate_lines(ev: dict) -> list[str]:
    """The gate's failure lines that only a ``--hier on`` run has."""
    out = []
    c = ev.get("contracts")
    if c and not c["ok"]:
        out += [f"interface contract: {e}" for e in cut.capped(c["errors"])]
    for r in ((ev.get("blocks") or {}).get("blocks") or {}).values():
        if not r["ok"]:
            out.append(f"block test: block {r['block']} does not pass alone: {cut.clip(r['why'], cut.FIELD_CHARS)}")
    out += [f"interface contract: {x}" for x in cut.capped([v["why"] for v in ev.get("contract_violations") or []])]
    return out


def summary(design) -> dict:
    data = contracts.load(design)
    return {"blocks": _blocks(data), "requirement_map": _read_json(design / "build" / "hier" / "requirement_map.json") or None,
            "block_results": sorted(_read_json(design / BLOCK_RESULTS))}


def record_requirement_map(design, result: dict) -> None:
    if result.get("map"):
        (design / "build" / "hier").mkdir(parents=True, exist_ok=True)
        (design / "build" / "hier" / "requirement_map.json").write_text(json.dumps(result["map"], indent=1))
