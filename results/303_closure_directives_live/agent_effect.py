"""Brief 303, part 3: where do the three placer-directive candidates fall in the closure search's order, and would a default search (budget 6, beam 3) reach them?

    python3 results/303_closure_directives_live/agent_effect.py        # no Vivado; writes records/agent_effect.json

For three feature sets (no path-class rule fires; a logic-bound path; a routing-bound path with high utilisation) it lists the candidate order the search uses
(agent.graph.closure_search.order, no priors) with place_directives set to all three names, and the position of each directive. The search's level 1 tries
at most the first 2 x beam = 6 ranked calls and at most beam = 3 runs; the budget is 6 runs (closure_search.search defaults)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from agent.graph import closure_recipes as R          # noqa: E402
from agent.graph import closure_search as CS          # noqa: E402

CASES = {
    "no path-class rule fires (WNS -0.5 only)": CS.Features(wns_ns=-0.5, place_directives=tuple(CS.PLACE_CANDIDATES)),
    "logic-bound (7 levels)": CS.Features(wns_ns=-0.5, logic_levels=7, place_directives=tuple(CS.PLACE_CANDIDATES)),
    "routing-bound (70 %), utilisation 75 %": CS.Features(wns_ns=-0.5, route_pct=70.0, util_pct=75.0, place_directives=tuple(CS.PLACE_CANDIDATES)),
}


def main() -> int:
    out = {"search_defaults": {"budget": 6, "beam": 3, "level1_ranked_calls_looked_at": 6}, "cases": {}}
    for name, f in CASES.items():
        calls = CS.order(f, R.ImplPlan(), R.Context(family="7series"))
        rows = [{"rank": i + 1, "recipe": c.recipe, "args": c.args, "weight": c.weight} for i, c in enumerate(calls)]
        pos = {c["args"]["directive"]: c["rank"] for c in rows if c["recipe"] == "impl_directive"}
        out["cases"][name] = {"n_calls": len(rows), "directive_ranks": pos, "first_directive_rank": min(pos.values()), "order": rows}
        print(f"{name}: {len(rows)} calls, directive ranks {pos}")
    (HERE / "records").mkdir(exist_ok=True)
    (HERE / "records" / "agent_effect.json").write_text(json.dumps(out, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
