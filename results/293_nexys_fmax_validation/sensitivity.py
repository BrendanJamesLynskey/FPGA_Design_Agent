"""Does the signature notice a wrong answer? Seeded single faults in the two library blocks, simulated with the harness (Icarus Verilog).

    python3 results/293_nexys_fmax_validation/sensitivity.py       # writes records/sensitivity.json

Each fault is one edit to a temporary copy of the block's RTL (the tree is not touched). The harness runs at 20000 cycles; a fault
is caught when the signature (or the word count) differs from the unmodified RTL's at the same length. This shows what a wrong
answer looks like to the signature, not whether a timing failure produces one: a late path gives a wrong value only when the
path is sensitised and the late value is captured.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
N = 20000
FAULTS = {
    "adc_histogram": ("ip_lib/adc_histogram/rtl/adc_histogram.sv", 0, [
        ("forwarding path dropped", "cur = (vw && bw == b1) ? cw : c1;", "cur = c1;"),
        ("increment by 2 once a bin holds 100 or more", "(cur == {CNT_W{1'b1}}) ? cur : cur + 1'b1;", "(cur == {CNT_W{1'b1}}) ? cur : (cur > 100 ? cur + 2 : cur + 1'b1);"),
        ("min_code compare reversed", "if (d1 < min_code) min_code <= d1;", "if (d1 > min_code) min_code <= d1;"),
    ]),
    "ipv4_udp_tx": ("ip_lib/ipv4_udp_tx/rtl/ipv4_udp_tx.sv", 1, [
        ("TTL byte off by one", "6'd22: hdr_byte = 8'(TTL);", "6'd22: hdr_byte = 8'(TTL) + 8'd1;"),
        ("IP identification does not count", "ident <= ident + 16'd1", "ident <= ident"),
    ]),
}


def run(block: int, rtl_override: tuple[str, str] | None) -> tuple[str, int]:
    with tempfile.TemporaryDirectory() as td:
        files = ["designs/b293_nexys_fmax/rtl/nv_core.sv", "designs/b293_nexys_fmax/rtl/nv_wrap_adc.sv",
                 "designs/b293_nexys_fmax/rtl/nv_wrap_utx.sv", "ip_lib/adc_histogram/rtl/adc_histogram.sv", "ip_lib/ipv4_udp_tx/rtl/ipv4_udp_tx.sv"]
        paths = []
        for f in files:
            if rtl_override and f == rtl_override[0]:
                p = Path(td) / Path(f).name
                p.write_text(rtl_override[1])
                paths.append(str(p))
            else:
                paths.append(str(ROOT / f))
        vvp = Path(td) / "t.vvp"
        subprocess.run(["iverilog", "-g2012", "-o", str(vvp), f"-Pnv_core_tb.BLOCK={block}", f"-Pnv_core_tb.NCYC={N}",
                        str(ROOT / "designs/b293_nexys_fmax/tb/nv_core_tb.sv")] + paths, check=True, capture_output=True, text=True)
        out = subprocess.run(["vvp", str(vvp)], check=True, capture_output=True, text=True).stdout
    m = re.search(r"sig=([0-9a-f]{8}) nfold=(\d+)", out)
    return m.group(1), int(m.group(2))


def main() -> int:
    res = []
    for blk, (f, b, faults) in FAULTS.items():
        base = run(b, None)
        src = (ROOT / f).read_text()
        for name, old, new in faults:
            if old not in src:
                raise SystemExit(f"{blk}: the text to edit is not in {f}: {old}")
            got = run(b, (f, src.replace(old, new, 1)))
            res.append({"block": blk, "fault": name, "reference": {"sig": base[0], "nfold": base[1]}, "faulty": {"sig": got[0], "nfold": got[1]},
                        "caught": got != base, "cycles": N})
            print(res[-1])
    (HERE / "records" / "sensitivity.json").write_text(json.dumps(res, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
