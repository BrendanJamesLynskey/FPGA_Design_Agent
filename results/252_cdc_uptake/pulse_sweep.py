"""Brief 252 item (aa): how close can pulses be across an xpm_cdc_pulse crossing before the delay model loses one?
Usage: python pulse_sweep.py <out.json>
For each clock pair (source ns, destination ns), the spacing in source clocks from 2 up to just above the UG974 minimum (flow/pulse_spacing.py), once in a zero-delay simulation and
once under flow/cdc_inject.py's delay model with seeds 1 to 8: pass or fail of the pulse-count monitor (flow/cdc_pulse_monitor.py) over 120 pulses.
A spacing of 1 source clock is not a sequence of separate pulses (the pulse input stays high) and is left out."""
import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import pulse_spacing as ps  # noqa: E402
from flow.tests import test_252_pulse_spacing as T  # noqa: E402

PAIRS = [(10.0, 20.0), (10.0, 14.0), (20.0, 7.0), (10.0, 10.5)]      # (source ns, destination ns): slower destination, a little slower, faster destination, nearly equal
SEEDS = (1, 2, 3, 4, 5, 6, 7, 8)
rows = []
root = Path(tempfile.mkdtemp())
for src, dst in PAIRS:
    T.SRC_NS, T.DST_NS = src, dst
    m = ps.min_spacing_ns(1000 / src, 1000 / dst)
    n_min = math.ceil(m["ug974_ns"] / src - 1e-9)
    for sp in range(2, n_min + 2):
        plain = T._run(sp, None, root)
        inj = [T._run(sp, s, root) for s in SEEDS]
        rows.append({"src_ns": src, "dst_ns": dst, "spacing_src_clocks": sp, "spacing_ns": sp * src, "ug974_min_ns": m["ug974_ns"], "book_min_ns": m["book_ns"], "meets_ug974": sp * src >= m["ug974_ns"] - 1e-9,
                     "plain_passes": plain, "inject_seeds_failing": [s for s, ok in zip(SEEDS, inj) if not ok], "inject_seeds_passing": sum(inj)})
        print(rows[-1], flush=True)
Path(sys.argv[1]).write_text(json.dumps({"pulses_per_run": 120, "seeds": list(SEEDS), "rows": rows}, indent=1) + "\n")
