"""Brief 355 A: run the stage-2 simulation gate (Verilator, then the Icarus cross-check under its 600 s cap, both in the sandbox image) on a copy of a run's design and
write what it returned. usage: press_gate.py <design folder under runs/> <out.json>"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from agent.core.runner import ContainerRunner            # noqa: E402
from agent.core.session import ROOT, Session             # noqa: E402
from agent.core.tools import available_sims              # noqa: E402
from agent.graph.run import simulate_gate                # noqa: E402

design = Path(sys.argv[1]).resolve()
s = Session(design=design, root=ROOT, runner=ContainerRunner(design, ROOT))
seen = []
inner = s.runner.run


def timed(kind, argv, cwd, env=None, timeout=600):
    r = inner(kind, argv, cwd, env, timeout)
    seen.append({"kind": kind, "sim": (env or {}).get("SIM"), "returncode": r.returncode, "seconds": r.seconds})
    return r


s.runner.run = timed
load, t0 = os.getloadavg()[0], time.time()
g = simulate_gate(s)
Path(sys.argv[2]).write_text(json.dumps({"date": time.strftime("%F %T"), "design": design.name, "simulators": list(available_sims()), "load_at_start": round(load, 2),
                                         "gate_wall_s": round(time.time() - t0, 1), "calls": seen, "gate": g,
                                         "seeds_with_results": sorted(p.parent.name for p in (design / "build/verif/sim").glob("seed*/results.xml"))}, indent=1) + "\n")
print(json.dumps(g, indent=1)[:3000])
