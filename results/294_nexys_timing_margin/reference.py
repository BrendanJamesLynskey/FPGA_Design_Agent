"""Reference signatures of brief 294: the harness RTL in Icarus Verilog with the test clock driven directly, and an independent Python model of add128.

    python3 results/294_nexys_timing_margin/reference.py [--rows add128 adcd] [--ncyc N] [--out reference.json] [--no-sim]

add128: compile designs/b294_nexys_margin/tb/m4_core_tb.sv with the harness RTL and run two starts of the test; the signature must be the same for both
starts. An independent Python model (LFSR, operand rule, 128-bit sum, XOR fold, CRC fold) must give the same signature. `--ncyc` gives a shorter run
(the RTL and the model are compared at several lengths in the tests). adcd: the harness of brief 293 gives the same signature as in
results/293_nexys_fmax_validation/reference.json; the same RTL in this design's core is simulated and must agree.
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

SEED, POLY, CRC = 0xC0DE1234, 0x80200003, 0x04C11DB7
M32, M128 = 0xFFFFFFFF, (1 << 128) - 1
NCYC = {"add128": 1 << 22, "adcd": 1 << 21}
RTL = {
    "add128": ["designs/b294_nexys_margin/rtl/m4_core.sv", "designs/b294_nexys_margin/rtl/m4_wrap_add.sv",
               "designs/b293_nexys_fmax/rtl/nv_wrap_adc.sv", "ip_lib/adc_histogram/rtl/adc_histogram.sv"],
}
RTL["adcd"] = RTL["add128"]
TB = "designs/b294_nexys_margin/tb/m4_core_tb.sv"
BLOCK = {"add128": 2, "adcd": 0}


def step(lf: int) -> int:
    return (lf >> 1) ^ (POLY if lf & 1 else 0)


def fold(words) -> int:
    sig = M32
    for w in words:
        sig = ((sig << 1) & M32) ^ (CRC if sig >> 31 else 0) ^ w
    return sig


def add_model(ncyc: int) -> tuple[int, int]:
    """Signature and word count of add128 for `ncyc` cycles: the operand rule of m4_wrap_add.sv and a 128-bit sum."""
    lf = step(SEED)                       # the first generating clock sees the LFSR one update after the seed
    sr = 0
    sig = M32
    for _ in range(ncyc):
        sr = ((sr << 32) | lf) & M128
        t = lf & 7
        if t < 3:
            a, b = M128, 1
        elif t < 6:
            a, b = M128, 0
        else:
            a, b = sr, ((sr & ((1 << 64) - 1)) << 64) | (sr >> 64)
        s = (a + b) & M128
        w = (s & M32) ^ ((s >> 32) & M32) ^ ((s >> 64) & M32) ^ ((s >> 96) & M32)
        sig = ((sig << 1) & M32) ^ (CRC if sig >> 31 else 0) ^ w
        lf = step(lf)
    return sig, ncyc


def simulate(row: str, ncyc: int) -> dict:
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "sim"
        subprocess.run(["iverilog", "-g2012", "-s", "m4_core_tb", f"-Pm4_core_tb.NCYC={ncyc}", f"-Pm4_core_tb.BLOCK={BLOCK[row]}", "-o", str(exe),
                        str(ROOT / TB), *[str(ROOT / f) for f in RTL[row]]], check=True, capture_output=True)
        t0 = time.monotonic()
        out = subprocess.run(["vvp", str(exe)], check=True, capture_output=True, text=True).stdout
        secs = time.monotonic() - t0
    starts = [re.search(r"sig=(\w+) nfold=(\d+) cycles=(\d+) errcnt=(\d+) errmask=(\w+)", ln) for ln in out.splitlines() if ln.startswith("M4-SIM")]
    if len(starts) != 2 or starts[0].groups()[:2] != starts[1].groups()[:2]:
        raise SystemExit(f"{row}: the two starts differ or are missing: {out}")
    m = starts[0]
    return {"sig": m.group(1), "nfold": int(m.group(2)), "cycles_to_done": int(m.group(3)), "errcnt": int(m.group(4)),
            "errmask": m.group(5), "ncyc": ncyc, "sim_seconds": round(secs, 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", nargs="*", default=["add128", "adcd"])
    ap.add_argument("--ncyc", type=int, default=0)
    ap.add_argument("--out", default=str(HERE / "reference.json"))
    ap.add_argument("--no-sim", action="store_true", help="the Python model only (add128)")
    a = ap.parse_args()
    res: dict = {"schema": "b294-reference/1", "seed": f"{SEED:08x}", "rows": {}}
    ver = subprocess.run(["iverilog", "-V"], capture_output=True, text=True).stdout.splitlines()[0]
    res["simulator"] = ver
    res["files_sha256"] = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in sorted({*RTL["add128"], TB})}
    for row in a.rows:
        n = a.ncyc or NCYC[row]
        r: dict = {"ncyc": n}
        if row == "add128":
            sig, nf = add_model(n)
            r["python_model_sig"] = f"{sig:08x}"
            if not a.no_sim:
                r.update(simulate(row, n))
                r["python_model_match"] = r["sig"] == r["python_model_sig"] and r["nfold"] == nf
                if r["errcnt"] != 0 or int(r["errmask"], 16) != 0:
                    raise SystemExit("add128: the fault-free simulation reported errors")
            else:
                r["sig"], r["nfold"] = r["python_model_sig"], nf
        else:
            r.update(simulate(row, n))
            ref293 = json.loads((ROOT / "results/293_nexys_fmax_validation/reference.json").read_text())["rows"]["adcd"]
            r["reference_293_sig"] = ref293["sig"]
            r["matches_293"] = r["sig"] == ref293["sig"] and r["nfold"] == ref293["nfold"] and n == ref293["ncyc"]
        res["rows"][row] = r
        print(row, {k: v for k, v in r.items() if k != "errmask"})
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
