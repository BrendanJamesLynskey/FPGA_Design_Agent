#!/usr/bin/env python3
"""Brief 287 real check: the strategy tournament on one own fixture, fir16 (ip_lib fir, lut_mult, TAPS 16, xc7a100t, out of context, 4 ns).

    python3 results/287_tournament_fingerprint/run_check.py <work dir>      # the caller holds a heavy slot (declared peak 4G)

Synthesises the block once (brief 284's fixture, same helper), then runs the tournament's implementation stage with three candidates:
default, netdelay_only (place ExtraNetDelay_high) and remap_netdelay (opt ExploreWithRemap + place ExtraNetDelay_high). Brief 284 measured the last two
as one placement on this block. Writes tournament.json and copies it to results/287_tournament_fingerprint/tournament_fir16.json.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "results" / "284_placement_fingerprint"))
import measure as M                                    # noqa: E402  (brief 284's synth helper)
from flow import tournament as T                       # noqa: E402

PROGRESS = Path("/home/brendan/Claude_sandbox/_handoff/fpga_agent/progress/287.log")
EXTRA = [{"id": "netdelay_only", "opt": "Default", "place": "ExtraNetDelay_high"},
         {"id": "remap_netdelay", "opt": "ExploreWithRemap", "place": "ExtraNetDelay_high"}]


def log(msg: str) -> None:
    with PROGRESS.open("a") as f:
        f.write(time.strftime("%F %T") + " " + msg + "\n")
    print(msg, flush=True)


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    M.PROGRESS = PROGRESS
    T.WORK = work
    dcp = M.synth("fir16", "fir", "lut_mult", {"TAPS": 16, "DATA_W": 16, "COEF_W": 16, "FOLD": 4}, 4.0, work / "fir16" / "synth" / "default")
    spec = {"name": "fir16", "part": M.PART, "top": "fir", "sources": [], "clock_ns": 4.0, "impl_extra": EXTRA}
    log(f"check: synthesis done, starting tournament impl (3 runs) from {dcp}")
    rec = T.run(spec, "impl", ["netdelay_only", "remap_netdelay"], 2, 1, src="default", take=False)
    shutil.copy(work / "fir16" / "impl" / "tournament.json", ROOT / "results" / "287_tournament_fingerprint" / "tournament_fir16.json")
    log(f"check: {rec['distinct']['text']}; " + "; ".join(f"{c['id']} rank {c['rank']} duplicate_of {c.get('duplicate_of')} WNS {c.get('wns_ns')}"
                                                         for c in rec["candidates"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
