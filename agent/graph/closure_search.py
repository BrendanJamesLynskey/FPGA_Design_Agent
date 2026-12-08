"""Brief 216: knowledge-guided, budgeted search over closure recipes.

For a design that misses timing (or closes with little margin), :func:`order` ranks concrete recipe calls from three sources that
are all recorded, none of them a model's opinion:

1. **path classes** of the failing report (``Features``: logic levels, fanout, routing share, hold, utilisation, destination pin),
   through the rules in :data:`RULES`, each with the knowledge-bank row or report it comes from;
2. **the family matrix**: a recipe not offered on the device family is not generated (``closure_recipes`` checks ``Context.family``);
3. **past results**: the mean routed-WNS gain of each recipe in the recorded runs (:class:`Priors`, built from
   ``results/178_tournament``), shrunk towards zero when seen on few designs, never including the design being ordered.

:func:`search` explores a small tree, depth at most 2, within a budget of implementation runs: the root is the default flow's result;
level 1 runs the best-ranked recipes one at a time from the root; level 2 adds the next compatible recipe to the best level-1 node. Every
result goes through the recipe's ``post_check`` and is kept only if it scores better than its parent (otherwise rolled back); the best
checkpoint is kept. The search stops when timing is met with the requested margin, when the budget is spent, or when the failing
slack is so large that no implementation recipe can plausibly close it (the RTL loop of ``closure.py`` takes over then).

**Duplicates (brief 284).** A run whose placement fingerprint (flow/placement_id.py: the hashes of the routed placement and routing the runner records)
equals an earlier node's is recorded as ``duplicate_of`` that node, is not a new result (it cannot be kept or become the best, and it does not fill a
beam place), and **still counts against the budget**: the Vivado run was spent, so the budget bounds cost and not the number of distinct results. The
result reports ``duplicates`` and ``distinct`` so that "N placements" is read as the number of distinct fingerprints. A run with no fingerprint is never a duplicate.

The runner is a callable, so the tests use recorded reports and the live runs use ``flow.closure_recipe_run``.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from agent.graph import closure_recipes as R
from flow import placement_id as PID

ROOT = Path(__file__).resolve().parents[2]
#: a failing slack worse than this is beyond what the recorded directive and option sweeps ever closed (178: best gain 0.69 ns): hand it to the RTL loop
HOPELESS_WNS_NS = -1.5
#: shrinkage of a recipe's mean past gain: n / (n + K) of the mean, so one design's win counts for a quarter
SHRINK_K = 3.0
#: brief 248: a pblock for the latency path is offered last. results/248_pblock/ measured it (3 designs x 3 arms x 5 placement settings, out of context,
#: xck26, Vivado 2026.1) against the pre-registered rule (median fast-path delay at least 5 % lower and no wider spread, on two of three designs); the
#: verdict and the numbers are in PBLOCK_REASON and results/248_pblock/decision.json. The weight is below every other rule's, so it is tried only after them.
PBLOCK_NAME = "fast_path"
PBLOCK_WEIGHT = 1.0
PBLOCK_REASON = ("a pblock for the latency path: measured in brief 248 (results/248_pblock, xck26, out of context) and it did not meet the pre-registered rule "
                 "(median fast-path delay at least 5 % lower with no wider spread, on two of three designs); tried only after the sweep")
#: brief 300: the placer directives a caller may ask the search to try (``Features.place_directives``), each with the reason it is offered. All three were
#: built on the real part (xc7a100tcsg324-1, Vivado 2026.1) by brief 299 and gave placements distinct from each other and from the no-directive builds by
#: brief 284's fingerprint (results/299_regpair_more_placements). Every name is in ``flow.prepare.PLACE_DIRECTIVES`` (a test keeps that true). They are weighted
#: 22 to 20, below the path-class rules, the named sets and the AMD sweep: 299 measured no timing gain from any of them, only that they give different placements to try.
PLACE_CANDIDATES: dict[str, str] = {
    "Explore": "place_design -directive Explore: a more thorough placer search; a distinct placement in brief 299",
    "AltSpreadLogic_high": "place_design -directive AltSpreadLogic_high: spreads logic to ease congestion; a distinct placement in brief 299",
    "ExtraNetDelay_high": "place_design -directive ExtraNetDelay_high: weights net delay more; a distinct placement in brief 299",
}
NOISE_NS = 0.05                                    # 178: differences under ~0.05 ns are inside placement noise; a candidate must beat its parent by more


@dataclass
class Features:
    """What the failing report says about the design (all optional: an unknown feature triggers no rule)."""
    wns_ns: float | None = None
    whs_ns: float | None = None
    logic_levels: int | None = None
    carry_chain: int | None = None
    max_fanout: int | None = None
    fanout_nets: tuple[str, ...] = ()
    route_pct: float | None = None                  # share of the worst path's delay that is routing
    destination: str = ""
    util_pct: float | None = None                   # the largest of LUT/FF use, percent of the device
    clock_ns: float | None = None
    # brief 248: the spec's latency-critical path, from the design's own latency-path definition (never from this report). All three must be given for the
    # pblock recipe to be offered: cell patterns (named instances), the LUTs those cells use, and legal SLICE columns/start row on the part (x0, x1, y0).
    fast_path_cells: tuple[str, ...] = ()
    fast_path_lut: int | None = None
    pblock_columns: tuple[int, int, int] | None = None
    # brief 300: placer directives to offer as candidates (names from flow.prepare.PLACE_DIRECTIVES; see PLACE_CANDIDATES). Empty by default: a search that is not
    # given any offers the candidates it always did.
    place_directives: tuple[str, ...] = ()

    @classmethod
    def from_digest(cls, dg: dict[str, Any]) -> "Features":
        """From ``flow.digest.build`` output (the shape closure.py reads: ``timing``, ``setup_path``, ``setup_features``)."""
        p, f, t = dg.get("setup_path") or {}, dg.get("setup_features") or {}, dg.get("timing") or {}
        return cls(wns_ns=t.get("wns_ns"), whs_ns=t.get("whs_ns"), logic_levels=f.get("logic_levels") or p.get("logic_levels"),
                   carry_chain=f.get("carry_chain"), max_fanout=f.get("max_fanout"),
                   fanout_nets=tuple(x for x in [f.get("max_fanout_net")] if x), route_pct=p.get("route_pct"),
                   destination=str(p.get("destination") or ""), clock_ns=t.get("period_ns"))

    @classmethod
    def from_path_report(cls, text: str, whs_ns: float | None = None, util_pct: float | None = None) -> "Features":
        """From one ``report_timing -path_type full`` text (what the build writes as worst_path.rpt): slack, period, logic levels, routing share and the
        highest-fanout net on the path with its name."""
        import re
        m = re.search(r"Slack \((?:VIOLATED|MET)\)\s*:\s*(-?[\d.]+)ns", text)
        per = re.search(r"period=([\d.]+)ns", text)
        lv = re.search(r"Logic Levels:\s+(\d+)", text)
        rp = re.search(r"route\s+[\d.]+ns \(([\d.]+)%\)", text)
        fo = [(int(a), b) for a, b in re.findall(r"net \(fo=(\d+),[^)]*\)\s+[\d.]+\s+[\d.]+\s+(\S+)", text)]
        top = max(fo, default=(None, ""))
        dst = re.search(r"Destination:\s+(\S+)", text)
        return cls(wns_ns=float(m.group(1)) if m else None, whs_ns=whs_ns, logic_levels=int(lv.group(1)) if lv else None,
                   max_fanout=top[0], fanout_nets=(top[1],) if top[1] else (), route_pct=float(rp.group(1)) if rp else None,
                   destination=dst.group(1) if dst else "", util_pct=util_pct, clock_ns=float(per.group(1)) if per else None)


# ---- rules: path class -> recipe calls, with a weight and the reason --------------------------------------------------------------
def _calls(f: Features, family: str) -> list[tuple[str, dict[str, Any], float, str]]:
    """Every (recipe, params, rule weight, reason) the features support. The weight orders rules; priors adjust within and across them."""
    out: list[tuple[str, dict[str, Any], float, str]] = []
    w = f.wns_ns if f.wns_ns is not None else 0.0
    route_bound = f.route_pct is not None and f.route_pct >= 55
    logic_bound = f.logic_levels is not None and f.logic_levels >= 4
    if f.whs_ns is not None and f.whs_ns < 0:
        out.append(("phys_opt_options", {"step": "post", "flags": ["hold_fix"]}, 90, f"hold slack {f.whs_ns} ns is negative: the hold repair pass"))
    if f.max_fanout and f.max_fanout >= 100 and f.fanout_nets:
        out.append(("fanout_replicate", {"nets": list(f.fanout_nets)[:4]}, 80, f"net {f.fanout_nets[0]} drives {f.max_fanout} loads on the failing path"))
        out.append(("max_fanout", {"nets": list(f.fanout_nets)[:4], "limit": 100}, 55, f"high-fanout net {f.fanout_nets[0]} ({f.max_fanout}): MAX_FANOUT"))
        out.append(("phys_opt_options", {"step": "phys", "flags": ["fanout_opt", "placement_opt"]}, 60, f"fanout {f.max_fanout} on the path"))
    if logic_bound:
        out.append(("retime", {"where": "synth"}, 70, f"{f.logic_levels} logic levels: retiming moves registers across the logic"))
        out.append(("amd_strategy", {"name": "Performance_Retiming"}, 62, f"{f.logic_levels} logic levels: AMD's retiming implementation set"))
    if route_bound:
        out.append(("amd_strategy", {"name": "Performance_NetDelay_high"}, 68, f"routing is {f.route_pct:.0f} % of the path delay"))
        out.append(("amd_strategy", {"name": "Performance_ExtraTimingOpt"}, 66, f"routing is {f.route_pct:.0f} % of the path delay"))
        out.append(("amd_strategy", {"name": "Performance_WLBlockPlacementFanoutOpt"}, 58, "routing-bound path: wirelength-driven placement"))
    if f.util_pct is not None and f.util_pct >= 70:
        out.append(("amd_strategy", {"name": "Congestion_SpreadLogic_high"}, 64, f"utilisation {f.util_pct:.0f} %: spread logic and route congestion-aware"))
    out += [("impl_set", {"name": n}, 28 - i, "a named directive set from the 178 tournament menu") for i, n in enumerate(
        ("aggressive", "extra_timing", "explore", "congestion", "extra_netdelay"))]
    # always offered, in the order the 178 evaluation found useful (the six menu sets and the AMD performance sets); weights below the path rules
    out += [("amd_strategy", {"name": n}, 30 - i, "the general performance sweep") for i, n in enumerate(
        ("Performance_Explore", "Performance_ExtraTimingOpt", "Performance_RefinePlacement", "Performance_NetDelay_high", "Performance_ExplorePostRoutePhysOpt",
         "Performance_WLBlockPlacement"))]
    unknown = [n for n in f.place_directives if n not in PLACE_CANDIDATES]
    if unknown:
        raise ValueError(f"place_directives {unknown} are not offered by the closure search (PLACE_CANDIDATES: {sorted(PLACE_CANDIDATES)})")
    out += [("impl_directive", {"step": "place", "directive": n}, 22 - i, PLACE_CANDIDATES[n]) for i, n in enumerate(f.place_directives)]
    out.append(("phys_opt_options", {"step": "post", "flags": ["placement_opt", "rewire", "critical_cell_opt"]}, 25,
                "a post-route phys_opt pass on the routed checkpoint (cheap: no re-placement)"))
    if w < -0.3 and not logic_bound:
        out.append(("retime", {"where": "phys"}, 20, "a large miss with no clear path class: phys_opt retiming"))
    if f.fast_path_cells and f.fast_path_lut and f.pblock_columns:
        x0, x1, y0 = f.pblock_columns
        region, _ = R.pblock_region(f.fast_path_lut, x0, x1, y0, family)
        out.append(("pblock", {"name": PBLOCK_NAME, "regions": [region], "cells": list(f.fast_path_cells)[:8]}, PBLOCK_WEIGHT, PBLOCK_REASON))
    return out


def _key(rid: str, args: dict[str, Any]) -> str:
    """The identity of a recipe call, for the priors table: recipe plus the one parameter that names it."""
    if rid == "amd_strategy":
        return "amd:" + args["name"]
    if rid == "impl_set":
        return args["name"]
    if rid == "impl_directive":                          # brief 300: only offered when Features.place_directives is set
        return f"dir:{args['step']}:{args['directive']}"
    if rid == "retime":
        return "retime:" + args["where"]
    if rid == "phys_opt_options":
        return f"phys:{args['step']}:" + "+".join(sorted(args["flags"]))
    return rid


@dataclass
class Priors:
    """Mean routed-WNS gain over the default flow, per recipe call, from recorded runs, with the number of designs behind each."""
    gain: dict[str, list[float]] = field(default_factory=dict)       # key -> one gain per design
    designs: dict[str, list[str]] = field(default_factory=dict)

    def add(self, design: str, key: str, g: float) -> None:
        self.gain.setdefault(key, []).append(g)
        self.designs.setdefault(key, []).append(design)

    def score(self, key: str, exclude: str | None = None) -> float:
        xs = [g for g, d in zip(self.gain.get(key, []), self.designs.get(key, [])) if d != exclude]
        return 0.0 if not xs else (sum(xs) / len(xs)) * len(xs) / (len(xs) + SHRINK_K)

    def n(self, key: str, exclude: str | None = None) -> int:
        return sum(1 for d in self.designs.get(key, []) if d != exclude)

    @classmethod
    def from_178(cls, root: Path | None = None) -> "Priors":
        """Gain of each implementation set over the default implementation **of the same synthesis**, per design, from ``results/178_tournament/runs``
        (so the synthesis choice never leaks into an implementation recipe's gain). Identical results of two synthesis candidates (same WNS, LUT, FF)
        count once. ``retime:synth`` is the gain of the ``retime`` synthesis with default place and route over the default synthesis."""
        root = root or ROOT / "results" / "178_tournament" / "runs"
        pr = cls()
        for dd in sorted(root.glob("*")):
            try:
                base = json.loads((dd / "impl_base.json").read_text())
                top = json.loads((dd / "impl_top2.json").read_text())
            except (OSError, ValueError):
                continue
            ok = [c for c in top["candidates"] if c.get("status") == "ok" and c.get("wns_ns") is not None]
            b0 = next((c for c in base["candidates"] if c["id"] == "default/default" and c.get("wns_ns") is not None), None)
            per_syn: dict[str, dict[str, float]] = {}
            for c in ok:
                syn, _, imp = c["id"].partition("/")
                per_syn.setdefault(syn, {})[imp] = c["wns_ns"]
            seen_sets: list[dict[str, float]] = []
            for syn, imps in per_syn.items():
                if "default" not in imps or imps in seen_sets:
                    continue
                seen_sets.append(imps)
                if syn in ("retime", "perf_retime") and b0:
                    pr.add(dd.name, "retime:synth", imps["default"] - b0["wns_ns"])
                for imp, w in imps.items():
                    if imp != "default":
                        pr.add(dd.name, imp, w - imps["default"])
        return pr


# ---- ordering -----------------------------------------------------------------------------------------------------------------------------
@dataclass
class Call:
    recipe: str
    args: dict[str, Any]
    weight: float
    prior: float
    n_prior: int
    reason: str

    @property
    def score(self) -> float:
        return self.weight + 40.0 * self.prior          # a prior of +0.25 ns is worth 10 weight points: past data adjusts, rules lead

    @property
    def key(self) -> str:
        return _key(self.recipe, self.args)


def order(f: Features, plan: R.ImplPlan, ctx: R.Context, priors: Priors | None = None, *, exclude: str | None = None) -> list[Call]:
    """Every legal recipe call for the plan, best first. A call that the recipe's own checks refuse (family, clash with the plan) is left out."""
    priors = priors or Priors()
    seen, out = set(), []
    for rid, args, wt, why in _calls(f, ctx.family):
        try:
            R.apply_recipe(plan, rid, args, ctx)
        except R.RecipeError:
            continue
        k = _key(rid, args)
        if k in seen:
            continue
        seen.add(k)
        out.append(Call(rid, args, float(wt), priors.score(k, exclude), priors.n(k, exclude), why))
    return sorted(out, key=lambda c: (-c.score, c.key))


# ---- search ---------------------------------------------------------------------------------------------------------------------------------
Runner = Callable[[R.ImplPlan, str], dict[str, Any]]      # (plan, node id) -> {status, wns_ns, tns_ns, whs_ns, lut, ff, clock_ns, runtime_s, ...}


def better(a: dict[str, Any], b: dict[str, Any], margin: float = 0.0) -> bool:
    """True when result ``a`` beats ``b``: failed runs lose; setup slack decides (a gain must exceed the 0.05 ns noise); once both reach the
    target ``margin`` the smaller netlist wins."""
    if a.get("status") != "ok" or a.get("wns_ns") is None:
        return False
    if b.get("status") != "ok" or b.get("wns_ns") is None:
        return True
    d = a["wns_ns"] - b["wns_ns"]
    if b["wns_ns"] >= margin and a["wns_ns"] >= margin:        # both at the target: the smaller netlist, then slack
        return (a.get("lut", 0) + a.get("ff", 0), -a["wns_ns"]) < (b.get("lut", 0) + b.get("ff", 0), -b["wns_ns"])
    return d > NOISE_NS


def met(r: dict[str, Any], margin: float = 0.0) -> bool:
    return r.get("status") == "ok" and (r.get("wns_ns") or -1e9) >= margin and (r.get("whs_ns") if r.get("whs_ns") is not None else 0.0) >= 0.0


@dataclass
class Node:
    id: str
    plan: R.ImplPlan
    outcome: dict[str, Any]
    parent: str | None
    call: dict[str, Any] | None = None
    kept: bool = False
    verdict: str = ""
    duplicate_of: str | None = None             # brief 284: the earlier node with the same placement and routing fingerprint
    same_placement_as: str | None = None        # the earlier node with the same placement but a different routing


@dataclass
class SearchResult:
    best: Node
    nodes: list[Node]
    runs: int
    stop: str
    journal: R.Journal
    hopeless: bool = False

    @property
    def duplicates(self) -> int:
        return sum(1 for n in self.nodes if n.duplicate_of)

    @property
    def distinct(self) -> int:
        """Distinct results among the root and the nodes that ran (a node without a fingerprint counts as its own result; one that did not run does not count)."""
        return PID.distinct([n.outcome.get("placement_id") or {} for n in self.nodes if n.parent is None or _ran(n)], by="result")

    @property
    def distinct_placements(self) -> int:
        return PID.distinct([n.outcome.get("placement_id") or {} for n in self.nodes if n.parent is None or _ran(n)], by="placement")

    def to_dict(self) -> dict[str, Any]:
        return {"best": self.best.id, "best_wns_ns": self.best.outcome.get("wns_ns"), "best_plan": self.best.plan.to_dict(), "runs": self.runs,
                "stop": self.stop, "hopeless": self.hopeless, "duplicates": self.duplicates, "distinct": self.distinct,
                "distinct_placements": self.distinct_placements,
                "nodes": [{"id": n.id, "parent": n.parent, "call": n.call, "wns_ns": n.outcome.get("wns_ns"), "whs_ns": n.outcome.get("whs_ns"),
                           "lut": n.outcome.get("lut"), "ff": n.outcome.get("ff"), "status": n.outcome.get("status"), "kept": n.kept,
                           "verdict": n.verdict, "duplicate_of": n.duplicate_of, "same_placement_as": n.same_placement_as,
                           "fingerprint": PID.identity(n.outcome.get("placement_id"))} for n in self.nodes],
                "rolled_back": self.journal.rolled_back()}


def _ran(n: "Node") -> bool:
    """A node that ran in Vivado (not one refused or without a synthesis checkpoint)."""
    return not n.verdict.startswith("unavailable") and n.outcome.get("status") != "no synth checkpoint"


def _find_twin(nodes: list["Node"], out: dict[str, Any]) -> tuple[str | None, str | None]:
    """(node with the same placement and routing, node with the same placement only) among the nodes that ran, by fingerprint; (None, None) without one."""
    mine = out.get("placement_id")
    ident, pk = PID.identity(mine), PID.placement_key(mine)
    if ident is None:
        return None, None
    same_place = None
    for n in nodes:
        if not (n.parent is None or _ran(n)) or n.duplicate_of:
            continue
        other = n.outcome.get("placement_id")
        if PID.identity(other) == ident:
            return n.id, None
        if same_place is None and PID.placement_key(other) == pk:
            same_place = n.id
    return None, same_place


def search(root_outcome: dict[str, Any], features: Features, ctx: R.Context, runner: Runner, *, budget: int = 6, beam: int = 3,
           margin: float = 0.0, priors: Priors | None = None, exclude: str | None = None, root_plan: R.ImplPlan | None = None,
           ordering: Callable[[Features, R.ImplPlan, R.Context], list[Call]] | None = None) -> SearchResult:
    """Explore at most ``budget`` implementation runs (the root's run is not counted: it is the build the loop already has).

    ``ordering`` replaces the knowledge-guided order (the baselines in the evaluation use it: menu order, random)."""
    plan0 = root_plan or R.ImplPlan()
    root = Node("n0", plan0, root_outcome, None, kept=True, verdict="root")
    nodes, journal, runs = [root], R.Journal(), 0
    best = root
    ordf = ordering or (lambda f, p, c: order(f, p, c, priors, exclude=exclude))

    def stop(why: str, hopeless: bool = False) -> SearchResult:
        return SearchResult(best, nodes, runs, why, journal, hopeless)

    if met(root_outcome, margin):
        return stop("the root already meets timing")
    if (root_outcome.get("wns_ns") is not None and root_outcome["wns_ns"] < HOPELESS_WNS_NS):
        return stop(f"setup slack {root_outcome['wns_ns']} ns is beyond the recorded reach of implementation recipes ({HOPELESS_WNS_NS} ns): "
                    "back to the RTL loop", hopeless=True)

    def try_call(parent: Node, c: Call) -> Node | None:
        nonlocal runs, best
        try:
            plan = R.apply_recipe(parent.plan, c.recipe, c.args, ctx)
        except R.RecipeError as e:
            journal.record(parent.plan, c.recipe, c.args, "refused", [str(e)], True)
            return None
        if any(n.plan.key() == plan.key() for n in nodes):
            return None                                           # the same plan was run: no second run
        runs += 1
        nid = f"n{len(nodes)}"
        out = runner(plan, nid)
        if str(out.get("status", "")).startswith("no synth checkpoint"):      # nothing ran: not a Vivado run, not a failure
            runs -= 1
            journal.record(parent.plan, c.recipe, c.args, "unavailable", [out["status"]], True, out)
            nodes.append(Node(nid, plan, out, parent.id, {"recipe": c.recipe, "args": c.args}, verdict="unavailable: " + out["status"]))
            return None
        why = R.post_check(parent.outcome, out, ctx)
        node = Node(nid, plan, out, parent.id, {"recipe": c.recipe, "args": c.args, "reason": c.reason, "weight": c.weight, "prior": round(c.prior, 4)})
        twin, same_place = _find_twin(nodes, out) if out.get("status") == "ok" else (None, None)
        node.same_placement_as = same_place
        if twin:                                                  # brief 284: the same placement and routing as an earlier node: not a new result
            node.duplicate_of = twin
            node.verdict = f"duplicate_of {twin}: same placement and routing fingerprint (counts against the budget, not a new result)"
            journal.record(parent.plan, c.recipe, c.args, "duplicate", [f"same fingerprint as {twin}"], True, out)
            nodes.append(node)
            return None
        if why:
            node.verdict = "invalid: " + "; ".join(why)
            journal.record(parent.plan, c.recipe, c.args, "invalid", why, True, out)
        elif better(out, parent.outcome, margin):
            node.kept, node.verdict = True, "kept"
            journal.record(parent.plan, c.recipe, c.args, "kept", [], False, out)
            if better(out, best.outcome, margin):
                best = node
        else:
            node.verdict = "rolled back: not better than its parent"
            journal.record(parent.plan, c.recipe, c.args, "not_better", [], True, out)
        nodes.append(node)
        return node

    # level 1: the top-ranked calls from the root, one at a time
    level1: list[Node] = []
    for c in ordf(features, plan0, ctx)[:max(beam, 1) * 2]:
        if runs >= budget or len(level1) >= beam:
            break
        n = try_call(root, c)
        if n is not None:
            level1.append(n)
            if met(n.outcome, margin) and not n.verdict.startswith("invalid"):
                return stop("timing met")
    # level 2: from the best node so far, the next calls that fit beside what it already has
    while runs < budget and best is not root:
        tried = False
        for c in ordf(features, best.plan, ctx):
            if runs >= budget:
                break
            n = try_call(best, c)
            if n is not None:
                tried = True
                if met(n.outcome, margin) and not n.verdict.startswith("invalid"):
                    return stop("timing met")
                break                                             # re-rank from the (possibly new) best
        if not tried:
            break
    return stop("budget spent" if runs >= budget else "no further recipe applies")


# ---- baselines for the evaluation ------------------------------------------------------------------------------------------------------------------
def shuffled(seed: int) -> Callable[[Features, R.ImplPlan, R.Context], list[Call]]:
    def f(feat: Features, plan: R.ImplPlan, ctx: R.Context) -> list[Call]:
        cs = order(feat, plan, ctx, None)
        random.Random(seed).shuffle(cs)
        return cs
    return f
