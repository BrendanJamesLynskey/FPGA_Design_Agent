"""Reference signatures of brief 296: the harness RTL (m6_core with each wrapper and library block) in Icarus Verilog with the test clock driven directly.

    python3 results/296_nexys_registered_margin/reference.py [--rows arp_base arp_reg igmp_base igmp_reg] [--ncyc N] [--out reference.json]

Each row is one variant of one block: the core is simulated for two starts of the test (the block is reset at each start) and the two must give the same
signature, word count and sub-signatures. The variants differ in latency, so each has its own reference. There is no independent model: the stimulus and the block
are both the RTL under test, so the signature shows that the board repeats the simulation, not that the block is right (the library's own benches do that).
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
D = "designs/b296_nexys_regpair"
ROWS = {  # row: (BLOCK, IMPL_SEL, library block source)
    "arp_base": (3, 0, "ip_lib/arp_responder/rtl/arp_responder.sv"),
    "arp_reg": (3, 1, "ip_lib/arp_responder/rtl/arp_responder.sv"),
    "igmp_base": (4, 0, "ip_lib/igmp_join/rtl/igmp_join.sv"),
    "igmp_reg": (4, 1, "ip_lib/igmp_join/rtl/igmp_join.sv"),
}
RTL = [f"{D}/rtl/m6_core.sv", f"{D}/rtl/m6_wrap_arp.sv", f"{D}/rtl/m6_wrap_igmp.sv", f"{D}/rtl/m6_igmp_rom.sv",
       "ip_lib/arp_responder/rtl/arp_responder.sv", "ip_lib/igmp_join/rtl/igmp_join.sv"]
TB = f"{D}/tb/m6_core_tb.sv"


def simulate(row: str, ncyc: int) -> dict:
    block, impl, _ = ROWS[row]
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "sim"
        subprocess.run(["iverilog", "-g2012", "-s", "m6_core_tb", f"-Pm6_core_tb.NCYC={ncyc}", f"-Pm6_core_tb.BLOCK={block}",
                        f"-Pm6_core_tb.IMPL_SEL={impl}", "-o", str(exe), str(ROOT / TB), *[str(ROOT / f) for f in RTL]], check=True, capture_output=True)
        t0 = time.monotonic()
        out = subprocess.run(["vvp", str(exe)], check=True, capture_output=True, text=True).stdout
        secs = time.monotonic() - t0
    starts = [re.search(r"sig=(\w+) nfold=(\d+) cycles=(\d+) errcnt=(\d+) sub=(\w+) (\w+) (\w+)", ln) for ln in out.splitlines() if ln.startswith("M6-SIM")]
    if len(starts) != 2 or starts[0].groups()[:2] != starts[1].groups()[:2] or starts[0].groups()[4:] != starts[1].groups()[4:]:
        raise SystemExit(f"{row}: the two starts differ or are missing: {out}")
    m = starts[0]
    # the registers read back errmask words 1..3 = sub0, sub1, sub2; the bench prints the words from the top, so sub2 sub1 sub0
    return {"sig": m.group(1), "nfold": int(m.group(2)), "cycles_to_done": int(m.group(3)), "sub": [m.group(7), m.group(6), m.group(5)],
            "ncyc": ncyc, "sim_seconds": round(secs, 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", nargs="*", default=list(ROWS))
    ap.add_argument("--ncyc", type=int, default=NCYC)
    ap.add_argument("--out", default=str(HERE / "reference.json"))
    a = ap.parse_args()
    res: dict = {"schema": "b296-reference/1", "seed": "c0de1234", "rows": {}}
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
