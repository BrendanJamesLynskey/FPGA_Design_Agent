"""Brief 252: the accuracy of ip_lib/ts_cross against the simulation time, over destination clock offsets, update intervals, synchroniser depths and the delay model.
Usage: python ts_cross_sweep.py <out dir>   (writes <out dir>/ts_cross_sweep.jsonl and ts_cross_sweep.json)
Each row is one simulation (Icarus 12 + cocotb, timescale 1 ns / 1 fs): the largest |time_o - true time| over every destination edge after the first update,
the bound of ip_lib/ts_cross/model.py accuracy_bound, and whether the run was inside it."""
import itertools
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ip_lib" / "ts_cross" / "tb"))
os.environ.setdefault("HIL_BUILD", str(Path(sys.argv[1]) / "build"))
import test_ts_cross_rtl as T  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
rec = out / "ts_cross_sweep.jsonl"
rec.write_text("")
rows = []
for stages, ppm, upd, seed in itertools.product((2, 3), (0, 100, -100), (200, 2000), (None, 1, 2)):
    tag = f"sw_{stages}_{ppm}_{upd}_{seed}".replace("-", "m")
    n = "30" if upd <= 200 else "10"
    cases, bad, build = T.build_and_run(tag, stages, 2, ppm, upd, seed, {"TS_RECORD": str(rec), "TS_N": n})
    print(tag, "FAILED" if bad else "ok", flush=True)
for line in rec.read_text().splitlines():
    r = json.loads(line)
    if r.get("busy"):
        continue
    rows.append({k: r[k] for k in ("stages", "ppm", "upd_src_clocks", "inject_seed", "samples", "min_err_ps", "max_err_ps", "max_abs_err_ps", "bound_ps")} | {"inside": r["max_abs_err_ps"] <= r["bound_ps"]})
(out / "ts_cross_sweep.json").write_text(json.dumps({"runs": len(rows), "inside_bound": sum(r["inside"] for r in rows), "rows": rows}, indent=1) + "\n")
print(len(rows), "runs;", sum(r["inside"] for r in rows), "inside the bound")
