"""cocotb bench for ip_lib/ce_sync (parameters from the environment: CS_W, CS_STAGES, CS_M).

1. clock by clock against model.py with d changed on the falling edge, random holds;
2. the declared latency range, measured at every enable phase, and both ends reached;
3. the input-hold contract: a level held M x (STAGES + 1) clocks is seen at q at every phase; a level shorter than M clocks can be missed (shown);
4. a metastability-injection model: d changes at random times near the sampling edge, stage 0 is forced to X and then to a random value after a random
   resolution delay shorter than the settling time it has (M periods); q is never X and moves from the old to the new value once. A negative control with
   a resolution delay longer than the settling time shows the X reaching q, so the check can fail.
"""
from __future__ import annotations

import os
import random

import cocotb
from cocotb.clock import Clock
from cocotb.handle import Force, Release
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.types import LogicArray

from ip_lib.ce_sync.model import CeSync, latency_range, min_stable_clocks

W = int(os.environ.get("CS_W", "1"))
STAGES = int(os.environ.get("CS_STAGES", "2"))
M = int(os.environ.get("CS_M", "2"))
T = 10  # ns


def _mask(v: int) -> int:
    return v & ((1 << W) - 1)


async def boot(dut, d0: int = 0):
    cocotb.start_soon(Clock(dut.dst_clk, T, unit="ns").start())
    dut.d.value = d0
    await FallingEdge(dut.dst_clk)


async def wait_phase(dut, phase: int):
    """Wait on falling edges until the enable counter shows `phase` (bounded: a stuck counter must fail, not hang)."""
    for _ in range(4 * M + 2):
        if int(dut.cnt.value) == phase:
            return
        await FallingEdge(dut.dst_clk)
    raise AssertionError(f"the enable counter never showed {phase} (M={M}): it is stuck or has the wrong period")


def q_int(dut):
    return int(dut.q.value)          # raises on X


@cocotb.test()
async def test_matches_model_clock_by_clock(dut):
    rng = random.Random(1)
    await boot(dut)
    mdl = CeSync(STAGES, M, 0)
    mdl.cnt = int(dut.cnt.value)               # the enable phase is arbitrary (free-running from configuration): start the model at the block's phase
    d = 0
    hold = 0
    for n in range(40 * M * STAGES):
        if hold == 0:
            d = rng.getrandbits(W)
            hold = rng.choice([1, 1, 2, M, M * STAGES, M * (STAGES + 1) + 1])
        hold -= 1
        dut.d.value = d                       # set on the falling edge: stable at the next rising edge
        await RisingEdge(dut.dst_clk)
        mdl.step(d)
        await FallingEdge(dut.dst_clk)
        assert q_int(dut) == mdl.q, f"clock {n}: q={q_int(dut)} model {mdl.q}"


@cocotb.test()
async def test_latency_range_and_both_ends_reached(dut):
    lo, hi = latency_range(STAGES, M)
    seen = set()
    await boot(dut)
    for phase in range(M):
        # settle low, then change d at a chosen clock so the sampling phase varies
        dut.d.value = 0
        for _ in range(M * (STAGES + 1) + 2):
            await FallingEdge(dut.dst_clk)
        await wait_phase(dut, phase)                  # change d just after the falling edge where the enable counter shows `phase`
        dut.d.value = (1 << W) - 1
        n = 0
        while True:
            await RisingEdge(dut.dst_clk)
            n += 1
            await FallingEdge(dut.dst_clk)
            if q_int(dut) == (1 << W) - 1:
                break
            assert n <= hi, "q never rose"
        assert lo <= n <= hi, f"phase {phase}: latency {n} outside {lo}..{hi}"
        seen.add(n)
    assert seen == set(range(lo, hi + 1)), f"across {M} phases the latencies {sorted(seen)} do not cover {lo}..{hi}"
    rec = os.environ.get("CS_RECORD")                    # results/251_ce_sync/sim_latency.jsonl: one line per parameter point
    if rec:
        import json
        with open(rec, "a") as f:
            f.write(json.dumps({"W": W, "STAGES": STAGES, "M": M, "measured_latencies": sorted(seen), "declared": [lo, hi]}) + "\n")


@cocotb.test()
async def test_input_hold_contract(dut):
    need = min_stable_clocks(STAGES, M)
    await boot(dut)
    hi_val = (1 << W) - 1
    for phase in range(M):
        dut.d.value = 0
        for _ in range(need + 2):
            await FallingEdge(dut.dst_clk)
        await wait_phase(dut, phase)
        dut.d.value = hi_val
        highs = 0
        for _ in range(need):
            await FallingEdge(dut.dst_clk)
            highs += q_int(dut) == hi_val
        dut.d.value = 0
        for _ in range(need + M):
            await FallingEdge(dut.dst_clk)
            highs += q_int(dut) == hi_val
        assert highs >= M, f"phase {phase}: a level held {need} clocks reached q for only {highs} clocks"
    # a level shorter than M clocks can be missed at some phase (the contract's other half): count the phases that miss it
    if M >= 2:
        missed = 0
        for phase in range(M):
            dut.d.value = 0
            for _ in range(need + 2):
                await FallingEdge(dut.dst_clk)
            await wait_phase(dut, phase)
            dut.d.value = hi_val
            await FallingEdge(dut.dst_clk)          # one clock only
            dut.d.value = 0
            seen = False
            for _ in range(need + M):
                await FallingEdge(dut.dst_clk)
                seen |= q_int(dut) == hi_val
            missed += not seen
        assert missed >= 1, "a one-clock pulse was seen at every phase: the contract's warning would be wrong"


async def _inject(dut, rng, n_events: int, max_resolve_ns: float, expect_x: bool) -> bool:
    """d changes at random times within one period of a sampling edge; stage 0 is forced to X for a random resolution delay, then to a random value."""
    stage0 = dut.gen_stage[0].st
    saw_x = False
    old = 0
    log: list[int] = []
    for _ in range(n_events):
        for _ in range(M * (STAGES + 1) + 2):                    # settle
            await FallingEdge(dut.dst_clk)
        old = q_int(dut)
        new = old ^ rng.randint(1, (1 << W) - 1)                 # every event is a real change of at least one bit
        # change d a little before a rising edge (inside the aperture), at a random offset of 0.1 to 2 ns
        await FallingEdge(dut.dst_clk)
        await Timer(int(1000 * (T // 2 - rng.uniform(0.1, 2.0))), unit="ps")
        dut.d.value = new
        en_next = int(dut.en.value) == 1
        await RisingEdge(dut.dst_clk)
        await Timer(1, unit="ps")
        if en_next:                                                # the enable edge sampled d inside the aperture: metastable
            stage0.value = Force(LogicArray("X" * W))
            await Timer(int(1000 * rng.uniform(0.05, max_resolve_ns)), unit="ps")
            pick = rng.getrandbits(W)                                  # each bit resolves to its old or its new value, independently
            stage0.value = Force((old & ~pick & ((1 << W) - 1)) | (new & pick))
            stage0.value = Release()
        trail: list[str] = []
        for _ in range(4 * M * (STAGES + 2)):
            await Timer(int(250 * T), unit="ps")                        # sample q four times per clock
            v = dut.q.value
            if not v.is_resolvable:
                saw_x = True
                trail.append("x")
            else:
                trail.append(str(int(v)))
        if not expect_x:
            assert "x" not in trail, f"q was X: {trail}"
            vals = [int(t) for i, t in enumerate(trail) if i == 0 or t != trail[i - 1]]
            same = ~(old ^ new) & ((1 << W) - 1)                 # bits that did not change never move
            assert all((v & same) == (old & same) for v in vals), f"an unchanged bit moved: {trail}"
            assert vals[-1] == new, f"q did not reach the new value {new}: {trail}"
            assert len(vals) <= 1 + 2 * W, f"q wandered: {trail}"
        log.append(old)
    return saw_x


@cocotb.test()
async def test_metastability_never_reaches_q(dut):
    if STAGES < 2:
        return
    rng = random.Random(7)
    await boot(dut)
    # resolution always shorter than the settling time stage 0 has (M periods, less a clock-to-q and setup allowance)
    await _inject(dut, rng, 40, M * T - 2.0, expect_x=False)


@cocotb.test()
async def test_negative_control_slow_resolution_reaches_q(dut):
    if STAGES != 2:
        return                                    # a longer chain absorbs more; the control is the 2-stage case
    rng = random.Random(11)
    await boot(dut)
    # resolution can last longer than the settling time of the next stage: X must then be seen at q, or the check above could not fail
    saw = await _inject(dut, rng, 60, 3 * M * T, expect_x=True)
    assert saw, "no X reached q with a resolution delay beyond the settling time: the injection does nothing"
