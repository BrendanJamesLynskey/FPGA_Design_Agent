"""Brief 300: the closure search's candidate list with no directive asked for, against the code at a git ref (default origin/main as of brief 300's start).

    python3 results/300_closure_place_directive/compare_default.py [ref]        # writes records/default_unchanged.json; exit 1 on any difference

Loads agent/graph/closure_search.py from the ref as a module next to the real one, then runs `order` on both for every combination of the features that
drive the rules (WNS, hold slack, logic levels, fanout, routing share, utilisation) and compares recipe, arguments, weight and reason, in order."""
from __future__ import annotations

import importlib.util
import itertools
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
REF = sys.argv[1] if len(sys.argv) > 1 else "20942c6ef"           # main when brief 300 started
from agent.graph import closure_recipes as R  # noqa: E402
from agent.graph import closure_search as NEW  # noqa: E402

src = subprocess.run(["git", "-C", str(ROOT), "show", f"{REF}:agent/graph/closure_search.py"], check=True, capture_output=True, text=True).stdout
spec = importlib.util.spec_from_loader("agent.graph._closure_search_ref", loader=None, origin="ref")
OLD = importlib.util.module_from_spec(spec)
OLD.__package__ = "agent.graph"
OLD.__file__ = str(ROOT / "agent" / "graph" / "closure_search.py")     # the module reads paths relative to its own file
sys.modules[spec.name] = OLD
exec(compile(src, f"closure_search@{REF}", "exec"), OLD.__dict__)

assert not hasattr(OLD.Features(), "place_directives") and hasattr(NEW.Features(), "place_directives")      # the two really are the old and the new code
ctx = R.Context(family="7series")
n = diff = 0
for w, wh, ll, fo, rp, ut in itertools.product([-0.1, -0.5, 0.2, None], [None, -0.1], [None, 3, 7], [None, 400], [None, 70.0], [None, 85.0]):
    kw = dict(wns_ns=w, whs_ns=wh, logic_levels=ll, max_fanout=fo, fanout_nets=("u/a",) if fo else (), route_pct=rp, util_pct=ut)
    a = [(c.recipe, c.args, c.weight, c.reason) for c in OLD.order(OLD.Features(**kw), R.ImplPlan(), ctx)]
    b = [(c.recipe, c.args, c.weight, c.reason) for c in NEW.order(NEW.Features(**kw), R.ImplPlan(), ctx)]
    n += 1
    diff += a != b
out = {"ref": REF, "feature_sets": n, "differences": diff, "identical": diff == 0}
(Path(__file__).resolve().parent / "records" / "default_unchanged.json").write_text(json.dumps(out, indent=1) + "\n")
print(out)
raise SystemExit(1 if diff else 0)
