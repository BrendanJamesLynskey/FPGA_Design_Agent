"""On-board self-check of the Fmax validation harness (brief 293; run by flow/board_check.py for every generated point).

Pass rule (pre-registered in results/293_nexys_fmax_validation/PREREG.md, written before any build or board run):
  - the configuration registers name this point (block, variant, MMCM multiplier and divider, cycle count);
  - the MMCM reports locked, and the test clock measured by the 1 ms gate is within 0.5 % of 100 MHz * M / O;
  - for each of two starts of the test (the second after the first one's done was cleared): done is seen, and the
    signature and the word count equal the reference of the row (results/293_nexys_fmax_validation/reference.json,
    the signature of the same RTL in Icarus Verilog with the same seed and cycle count).
A clock outside the 0.5 % band, or an MMCM that is not locked, makes the run void (reported, and not a pass).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from shell.host import protocol as p

DESIGN_ID = 0x4232_3933          # "B293"
CTRL, STATUS, SIG, NFOLD, FCNT, CFG0, CFG1, CFG2 = (p.WINDOW_BASE + i for i in range(8))
REF = Path(__file__).resolve().parents[2] / "results" / "293_nexys_fmax_validation" / "reference.json"
FREQ_TOL = 0.005
START_TIMEOUT_S = 10.0


def _wait(sh: Any, want_done: bool, timeout_s: float) -> int:
    t0 = time.monotonic()
    while True:
        st = sh.read(STATUS)
        if bool(st & 1) == want_done:
            return st
        if time.monotonic() - t0 > timeout_s:
            raise TimeoutError(f"done did not become {int(want_done)} (status 0x{st:X})")


def check_point(sh: Any, cfg: dict[str, Any]) -> dict[str, Any]:
    """Run the pass rule above for the point `cfg` (row, kind, block, impl, mmcm_m, mmcm_o, ncyc)."""
    ref = json.loads(REF.read_text())["rows"][cfg["row"]]
    res: dict[str, Any] = {"row": cfg["row"], "kind": cfg["kind"], "pass": False, "void": False}
    c0, c1, c2 = sh.read(CFG0), sh.read(CFG1), sh.read(CFG2)
    want_c0 = (cfg["block"] << 24) | (cfg["impl"] << 16) | (cfg["mmcm_m"] << 8) | cfg["mmcm_o"]
    res["config"] = {"cfg0": f"0x{c0:08X}", "expected_cfg0": f"0x{want_c0:08X}", "khz": c1, "ncyc": c2}
    if c0 != want_c0 or c2 != cfg["ncyc"]:
        res["why"] = "the configuration registers do not name this point (wrong bitstream)"
        return res
    # the test clock: lock, then the 1 ms gate
    st = sh.read(STATUS)
    res["locked"] = bool(st & 2)
    sh.write(CTRL, 0x2)
    t0 = time.monotonic()
    while sh.read(STATUS) & 4:
        if time.monotonic() - t0 > 2.0:
            res["why"] = "the frequency measurement did not finish"
            return res
    khz = sh.read(FCNT)
    res["measured_khz"], res["expected_khz"] = khz, c1
    res["freq_error"] = round(khz / c1 - 1.0, 6)
    if not res["locked"] or abs(khz / c1 - 1.0) > FREQ_TOL:
        res["void"] = True
        res["why"] = "void: the MMCM is not locked or the test clock is outside 0.5 % of the intended frequency"
        return res
    starts = []
    for n in (1, 2):
        sh.write(CTRL, 0x1)
        try:
            st = _wait(sh, True, START_TIMEOUT_S)
        except TimeoutError as e:
            starts.append({"start": n, "done": False, "why": str(e)})
            break
        sig, nf = sh.read(SIG), sh.read(NFOLD)
        ok = f"{sig:08x}" == ref["sig"] and nf == ref["nfold"]
        starts.append({"start": n, "done": True, "sig": f"{sig:08x}", "nfold": nf, "match": ok})
        sh.write(CTRL, 0x0)
        _wait(sh, False, 2.0)
    res["starts"] = starts
    res["reference"] = {"sig": ref["sig"], "nfold": ref["nfold"]}
    res["pass"] = len(starts) == 2 and all(s.get("done") and s["match"] for s in starts)
    return res
