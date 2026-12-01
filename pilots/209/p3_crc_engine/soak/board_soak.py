"""p3 soak on the board: the three plans of RUNBOOK.md, one record per run (brief 259). NOT RUN: written for the owner's go-ahead.

Never programs the board (the bitstream is already loaded) and never writes flash. It talks to the soak window and the design's own
registers over the JTAG register bus, selected by cable serial. A plan is a list of runs; every run is compared with the C reference (p3_ref.c,
written from the specification) at the full 32-bit width, and checked at a checkpoint every 30 s (the wrapper latches count and signature together);
a mismatch is run again and sorted (flow.soak.triage); the first bad checkpoint bounds where it went wrong.

    plan smoke : 8 seeds x 1e8 operations (about 4 s each), INIT one draw in 65536 (so INIT is exercised too)
    plan wrap  : 3 seeds x 2.5e10 operations (about 17 min each), INIT never: BYTE_COUNT wraps about 10 times and BUSY_CYCLES about 3 times (measured per operation in the README)
    plan long  : 6 seeds x 1.0e11 operations each, repeated for the hours the owner allows (about 67 min each)
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from p3_soak import c_ref, table  # noqa: E402

from flow import soak  # noqa: E402

PLANS = {
    "smoke": {"seeds": list(range(1, 9)), "n_ops": 100_000_000, "rare": 0xFFFF, "repeat": 1},
    "wrap": {"seeds": [101, 102, 103], "n_ops": 25_000_000_000, "rare": 0x80000000, "repeat": 1},
    "long": {"seeds": [201, 202, 203, 204, 205, 206], "n_ops": 100_000_000_000, "rare": 0x80000000, "repeat": None},
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", choices=sorted(PLANS))
    ap.add_argument("--cable", required=True, help="the JTAG cable serial of the owner's board (never 'the first target')")
    ap.add_argument("--hours", type=float, default=0.0, help="long plan: stop starting new runs after this many hours")
    ap.add_argument("--out", type=Path, default=HERE / "results")
    a = ap.parse_args(argv)
    from flow.host_transport import VivadoBus
    p = PLANS[a.plan]
    ents = table()
    run_ref, ref_at = c_ref(32)
    ref = {"p3_ref.c": run_ref}
    bus = VivadoBus(a.cable)
    t0, rounds, recs = time.time(), 0, []
    a.out.mkdir(exist_ok=True)
    try:
        while True:
            rec = soak.run_soak(bus, ents, ref, p["seeds"], p["n_ops"], p["rare"], ref_at=ref_at, snap_every_s=30.0, poll_s=1.0,
                                timeout_s=p["n_ops"] / 20e6 + 120)
            rec["round"], rec["elapsed_s"], rec["plan"] = rounds, round(time.time() - t0), a.plan
            recs.append(rec)
            (a.out / f"board_{a.plan}.json").write_text(json.dumps(recs, indent=1) + "\n")
            rounds += 1
            if not rec["ok"] or p["repeat"] is not None and rounds >= p["repeat"] or p["repeat"] is None and (time.time() - t0) / 3600 >= a.hours:
                return 0 if rec["ok"] else 1
    finally:
        bus.close()


if __name__ == "__main__":
    sys.exit(main())
