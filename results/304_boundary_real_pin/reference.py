"""Reference results of brief 304: the harness RTL (m6_core with the pad modelled as a wire) in Icarus Verilog with the test clock driven directly.

    python3 results/304_boundary_real_pin/reference.py [--rows pad_fab pad_iob] [--ncyc N] [--out reference.json]

Each row is one placement of the registers at the pad (fabric registers, or packed into the pad logic; the RTL differs only by the IOB attribute, which the simulator
ignores, so the two rows must agree). The core is simulated for two starts of the test and the two must give the same signature, word count, error count (0) and the
three sub-signatures (rise errors 0, fall errors 0, ones read). With the pad a wire there is no independent model of the pad: the reference shows that the board repeats
the simulation, and that a loop that is timed gives no error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

NCYC = 1 << 20
D = "designs/b304_nexys_realpin"
ROWS = {"pad_fab": 0, "pad_iob": 1}                   # row: IMPL_SEL
RTL = [f"{D}/rtl/m6_core.sv"]
TB = f"{D}/tb/m6_core_tb.sv"


def simulate(row: str, ncyc: int, extra: tuple[str, ...] = ()) -> dict:
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "sim"
        subprocess.run(["iverilog", "-g2012", "-s", "m6_core_tb", f"-Pm6_core_tb.NCYC={ncyc}", f"-Pm6_core_tb.IMPL_SEL={ROWS[row]}", *extra,
                        "-o", str(exe), str(ROOT / TB), *[str(ROOT / f) for f in RTL]], check=True, capture_output=True)
        t0 = time.monotonic()
        out = subprocess.run(["vvp", str(exe)], check=True, capture_output=True, text=True).stdout
        secs = time.monotonic() - t0
    starts = [re.search(r"sig=(\w+) nfold=(\d+) cycles=(\d+) errcnt=(\d+) sub=(\w+) (\w+) (\w+)", ln) for ln in out.splitlines() if ln.startswith("M6-SIM")]
    if len(starts) != 2 or starts[0].groups()[:2] != starts[1].groups()[:2] or starts[0].groups()[3:] != starts[1].groups()[3:]:
        raise SystemExit(f"{row}: the two starts differ or are missing: {out}")
    m = starts[0]
    # the registers read back errmask words 1..3 = rise errors, fall errors, ones read; the bench prints the words from the top, so ones fall rise
    return {"sig": m.group(1), "nfold": int(m.group(2)), "errcnt": int(m.group(4)), "cycles_to_done": int(m.group(3)), "sub": [m.group(7), m.group(6), m.group(5)],
            "ncyc": ncyc, "sim_seconds": round(secs, 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", nargs="*", default=list(ROWS))
    ap.add_argument("--ncyc", type=int, default=NCYC)
    ap.add_argument("--out", default=str(HERE / "reference.json"))
    a = ap.parse_args()
    res: dict = {"schema": "b304-reference/1", "seed": "c0de1234", "rows": {}}
    res["simulator"] = subprocess.run(["iverilog", "-V"], capture_output=True, text=True).stdout.splitlines()[0]
    res["files_sha256"] = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in sorted({*RTL, TB})}
    for row in a.rows:
        r = simulate(row, a.ncyc)
        res["rows"][row] = r
        print(row, r, flush=True)
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
