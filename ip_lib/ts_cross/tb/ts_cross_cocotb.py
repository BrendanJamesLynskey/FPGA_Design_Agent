"""cocotb bench for ip_lib/ts_cross (parameters from the environment; periods in femtoseconds so that a few ppm of clock offset can be set).

Time unit: picoseconds. The source clock is the reference: src_time at each source edge is that edge's simulation time, so the true time at any instant is the simulation time.
The destination clock runs TS_PPM ppm away from the nominal period INC was made from. At every destination edge after the first update the bench reads time_o and
compares it with the simulation time of that edge.

1. test_error_within_bound: the largest |time_o - true time| over the run is within model.accuracy_bound (and is recorded: TS_RECORD=<json path>);
2. test_one_epoch_per_request: requests made while src_busy are ignored; epoch rises by one per accepted request and upd_p is one clock wide;
3. test_free_running_between_updates: between two updates time_o advances by INC / 2^F (rounded) per destination clock and never stalls.
Under flow/cdc_inject.py's delay model (FDA_CDC_INJECT_SEED) the first stage of each chain may take one extra clock: the same bound must hold.
"""
from __future__ import annotations

import json
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer
from cocotb.utils import get_sim_time

from ip_lib.ts_cross import model

SRC_FS = int(os.environ.get("TS_SRC_FS", "10000000"))            # 100 MHz source (time-of-day) clock
DST_NOM_FS = int(os.environ.get("TS_DST_NOM_FS", "6206060"))      # the nominal period INC was made from (161.1328125 MHz)
PPM = float(os.environ.get("TS_PPM", "0"))
STAGES = int(os.environ.get("TS_STAGES", "2"))
ASTAGES = int(os.environ.get("TS_ASTAGES", "2"))
F = int(os.environ.get("TS_F", "16"))
UPD = int(os.environ.get("TS_UPD", "200"))                         # source clocks between requests
N_UPD = int(os.environ.get("TS_N", "30"))
DST_FS = 2 * round(DST_NOM_FS * (1 + PPM * 1e-6) / 2)             # the clock needs an even period in fs
W = int(os.environ.get("TS_W", "64"))


async def start_clocks(dut):
    cocotb.start_soon(Clock(dut.src_clk, SRC_FS, unit="fs").start())
    await Timer(3100, unit="ps")                                   # unrelated phase
    cocotb.start_soon(Clock(dut.dst_clk, DST_FS, unit="fs").start())


async def source_side(dut, n_req: int, upd: int, extra_requests: bool = False):
    """Drive src_time (= the time of the NEXT source edge, in ps) and one src_update pulse every ``upd`` source clocks."""
    dut.src_update.value = 0
    dut.src_time.value = 0
    cyc = 0
    sent = 0
    while sent < n_req:
        await RisingEdge(dut.src_clk)
        cyc += 1
        dut.src_time.value = round((get_sim_time("fs") + SRC_FS) / 1000)
        fire = cyc % upd == 0 or (extra_requests and cyc % upd in (1, 2))
        dut.src_update.value = 1 if fire else 0
        sent += 1 if cyc % upd == 0 else 0
    await RisingEdge(dut.src_clk)
    dut.src_update.value = 0


@cocotb.test()
async def test_error_within_bound(dut):
    await start_clocks(dut)
    src = cocotb.start_soon(source_side(dut, N_UPD, UPD))
    errs, steps, last = [], [], None
    n_valid = 0
    for _ in range(int(N_UPD * UPD * SRC_FS / DST_FS) + 400):
        await RisingEdge(dut.dst_clk)
        t_edge = get_sim_time("fs") / 1000                         # ps
        await Timer(1, unit="ps")
        if int(dut.valid.value):
            v = int(dut.time_o.value)
            e = v - t_edge
            if int(dut.upd_p.value) == 0 and last is not None:
                pass
            errs.append(e)
            n_valid += 1
    src.cancel()
    assert n_valid > 100, "the destination never became valid"
    dst_p = DST_FS / 1000
    b = model.accuracy_bound(STAGES, dst_p, abs(PPM) + 0.2, UPD * SRC_FS / 1000, SRC_FS / 1000, ASTAGES)
    worst = max(abs(e) for e in errs)
    # the load offset fixes the mean error near zero; the first update's own value is the source's time at the sample edge, so error starts inside the same window
    rec = {"ppm": PPM, "stages": STAGES, "astages": ASTAGES, "upd_src_clocks": UPD, "src_ps": SRC_FS / 1000, "dst_ps": dst_p, "inject_seed": os.environ.get("FDA_CDC_INJECT_SEED"),
           "samples": len(errs), "max_abs_err_ps": worst, "min_err_ps": min(errs), "max_err_ps": max(errs), "bound_ps": b["total"], "bound_terms": b}
    cocotb.log.info("ts_cross: " + json.dumps(rec))
    if os.environ.get("TS_RECORD"):
        with open(os.environ["TS_RECORD"], "a") as f:
            f.write(json.dumps(rec) + "\n")
    assert worst <= b["total"], f"time_o was {worst:.1f} ps from the true time, above the bound {b['total']:.1f} ps ({b})"


async def busy_durations(dut, out: list):
    """Source-side src_busy high time, in ps, for each request."""
    t0 = None
    while True:
        await RisingEdge(dut.src_clk)
        await Timer(1, unit="ps")
        b = int(dut.src_busy.value)
        if b and t0 is None:
            t0 = get_sim_time("fs") / 1000
        elif not b and t0 is not None:
            out.append(get_sim_time("fs") / 1000 - t0)
            t0 = None


@cocotb.test()
async def test_one_epoch_per_request(dut):
    await start_clocks(dut)
    n = 8
    busy: list = []
    cocotb.start_soon(busy_durations(dut, busy))
    src = cocotb.start_soon(source_side(dut, n, 120, extra_requests=True))     # two more src_update pulses follow each request while it is in flight
    eps, ups, prev_ep, wide = [], 0, None, 0
    for _ in range(int(n * 120 * SRC_FS / DST_FS) + 300):
        await RisingEdge(dut.dst_clk)
        await Timer(1, unit="ps")
        ep = int(dut.epoch.value)
        up = int(dut.upd_p.value)
        if prev_ep is not None and ep != prev_ep:
            eps.append(ep - prev_ep)
        if up:
            ups += 1
        prev_ep = ep
    src.cancel()
    dst_p, src_p = DST_FS / 1000, SRC_FS / 1000
    hi = model.round_trip(STAGES, ASTAGES, dst_p, src_p)
    assert busy and all(STAGES * dst_p <= d <= hi for d in busy), f"src_busy was high {min(busy):.0f} to {max(busy):.0f} ps, expected {STAGES * dst_p:.0f} to {hi:.0f} ps"
    if os.environ.get("TS_RECORD"):
        with open(os.environ["TS_RECORD"], "a") as f:
            f.write(json.dumps({"busy": True, "stages": STAGES, "astages": ASTAGES, "ppm": PPM, "inject_seed": os.environ.get("FDA_CDC_INJECT_SEED"), "busy_min_ps": min(busy), "busy_max_ps": max(busy), "model_max_ps": hi}) + "\n")
    assert eps and all(d == 1 for d in eps), f"epoch moved by {eps}"
    assert len(eps) in (n, n - 1, n + 1) and abs(ups - len(eps)) <= 1, f"{len(eps)} epoch steps, {ups} update pulses"


@cocotb.test()
async def test_free_running_between_updates(dut):
    await start_clocks(dut)
    src = cocotb.start_soon(source_side(dut, 3, 400))
    inc = model.inc_for(DST_NOM_FS / 1000, F) / (1 << F)
    vals = []
    for _ in range(int(3 * 400 * SRC_FS / DST_FS)):
        await RisingEdge(dut.dst_clk)
        await Timer(1, unit="ps")
        vals.append((int(dut.time_o.value), int(dut.upd_p.value)))
    src.cancel()
    quiet = [(a, b) for (a, ua), (b, ub) in zip(vals, vals[1:]) if not ua and not ub]
    assert len(quiet) > 200
    steps = {b - a for a, b in quiet}
    assert steps <= {int(inc), int(inc) + 1}, f"time_o advanced by {sorted(steps)} per clock between updates, expected {inc:.4f}"
