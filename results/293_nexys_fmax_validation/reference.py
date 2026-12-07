"""Reference signatures of brief 293: the harness RTL in Icarus Verilog with the test clock driven directly.

    python3 results/293_nexys_fmax_validation/reference.py [--rows adcd adcb utx utl] [--out reference.json]

For each row: compile designs/b293_nexys_fmax/tb/nv_core_tb.sv with the harness and library RTL, run it (two starts of the
test), and record the signature and word count. A signature that differs between the two starts is an error. For the adc rows an
independent Python model (LFSR, sample gating, histogram, signature) must give the same signature.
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
sys.path.insert(0, str(HERE))
import points  # noqa: E402

SEED, POLY, CRC = 0xC0DE1234, 0x80200003, 0x04C11DB7
M32 = 0xFFFFFFFF
RTL = ["designs/b293_nexys_fmax/rtl/nv_core.sv", "designs/b293_nexys_fmax/rtl/nv_wrap_adc.sv",
       "designs/b293_nexys_fmax/rtl/nv_wrap_utx.sv", "ip_lib/adc_histogram/rtl/adc_histogram.sv",
       "ip_lib/ipv4_udp_tx/rtl/ipv4_udp_tx.sv"]
TB = "designs/b293_nexys_fmax/tb/nv_core_tb.sv"
START_OFFSET = 146          # test-clock cycle (from the start cycle) of the first sample: start, 145 clear clocks (see nv_wrap_adc.sv)


def fold(words: list[int]) -> int:
    sig = M32
    for w in words:
        sig = ((sig << 1) & M32) ^ (CRC if sig >> 31 else 0) ^ w
    return sig


def adc_model(ncyc: int, samp_w: int = 12, bin_w: int = 6) -> tuple[int, int]:
    lf = SEED
    for _ in range(START_OFFSET):
        lf = (lf >> 1) ^ (POLY if lf & 1 else 0)
    counts = [0] * (1 << bin_w)
    data, mn, mx, tot = 0, (1 << samp_w) - 1, 0, 0
    for _ in range(ncyc):
        if lf & 0xF:                      # s_valid and s_data are registered together: the sample is the value after the update
            pass
        valid = (lf & 0xF) != 0
        if (lf >> 8) & 3:
            data = (lf >> 16) & 0xFFF
        if valid:
            counts[data >> (samp_w - bin_w)] += 1
            mn, mx, tot = min(mn, data), max(mx, data), tot + 1
        lf = (lf >> 1) ^ (POLY if lf & 1 else 0)
    words = [(i << 16) | c for i, c in enumerate(counts)] + [mn, mx, tot, 0]
    return fold(words), len(words)


def simulate(row: str, ncyc: int | None = None) -> dict:
    r = points.ROWS[row]
    n = ncyc or r["ncyc"]
    with tempfile.TemporaryDirectory() as td:
        vvp = Path(td) / "t.vvp"
        cmd = ["iverilog", "-g2012", "-o", str(vvp), f"-Pnv_core_tb.BLOCK={r['block']}", f"-Pnv_core_tb.IMPL_SEL={r['impl']}",
               f"-Pnv_core_tb.MAX_PAYLOAD={r['payload']}", f"-Pnv_core_tb.NCYC={n}", str(ROOT / TB)] + [str(ROOT / f) for f in RTL]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        t0 = time.monotonic()
        out = subprocess.run(["vvp", str(vvp)], check=True, capture_output=True, text=True).stdout
        secs = time.monotonic() - t0
    got = [re.search(r"sig=([0-9a-f]{8}) nfold=(\d+) cycles=(\d+)", l) for l in out.splitlines() if l.startswith("NV-SIM")]
    got = [(m.group(1), int(m.group(2)), int(m.group(3))) for m in got if m]
    if len(got) != 2 or got[0][:2] != got[1][:2]:
        raise SystemExit(f"{row}: the two starts differ or did not both finish: {got}")
    res = {"sig": got[0][0], "nfold": got[0][1], "cycles_to_done": got[0][2], "ncyc": n, "sim_seconds": round(secs, 1)}
    if r["block"] == 0:
        s, nf = adc_model(n)
        res["python_model_sig"], res["python_model_match"] = f"{s:08x}", (f"{s:08x}" == got[0][0] and nf == got[0][1])
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", nargs="*", default=list(points.ROWS))
    ap.add_argument("--out", type=Path, default=HERE / "reference.json")
    ap.add_argument("--ncyc", type=int, default=None, help="shorter run, for trying the script (not written to the record)")
    a = ap.parse_args()
    rows = {}
    for row in a.rows:
        rows[row] = simulate(row, a.ncyc)
        print(row, rows[row], flush=True)
    if a.ncyc is None:
        files = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in RTL + [TB]}
        ver = subprocess.run(["iverilog", "-V"], capture_output=True, text=True).stdout.splitlines()[0]
        a.out.write_text(json.dumps({"schema": "b293-reference/1", "simulator": ver, "seed": f"{SEED:08x}", "files_sha256": files,
                                     "rows": rows}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
