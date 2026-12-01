"""cocotb bench of soak_sim_top (brief 259): programs the soak window like the host script does, runs each seed, records the
signature and the trace of every folded read (op index, address, value), written to $SOAK_OUT."""
import json
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

BASE = 0x800


async def cyc(dut, we=0, re=0, addr=0, wdata=0):
    dut.h_we.value, dut.h_re.value, dut.h_addr.value, dut.h_wdata.value = we, re, addr, wdata
    await RisingEdge(dut.clk)
    await Timer(1, "ns")


async def wr(dut, a, v):
    await cyc(dut, we=1, addr=a, wdata=v)
    await cyc(dut)


async def rd(dut, a):
    await cyc(dut, re=1, addr=a)
    await cyc(dut)
    return int(dut.h_rdata.value)


@cocotb.test()
async def soak_seeds(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value = 1
    await cyc(dut)
    for _ in range(8):
        await RisingEdge(dut.clk)
    await Timer(1, "ns")
    dut.rst.value = 0
    await cyc(dut)
    seeds = [int(x) for x in os.environ["SOAK_SEEDS"].split(",")]
    n_ops, rare = int(os.environ["SOAK_N_OPS"]), int(os.environ["SOAK_RARE"])
    assert await rd(dut, BASE) == 0x50AC0001
    out = {}
    trace = []
    state = {"on": False}

    async def monitor():                      # the fold edge: ph 3, a read pending (values are those the RTL uses at that edge)
        while True:
            await RisingEdge(dut.clk)
            u = dut.u_soak
            if int(u.running.value) and not int(u.rstp.value) and int(u.ph.value) == 3 and int(u.rd_pending.value):
                trace.append([int(u.ops.value), int(u.s_addr.value), int(dut.c_rdata.value)])

    cocotb.start_soon(monitor())
    for s in seeds:
        trace.clear()
        await wr(dut, BASE + 8, s & 0xFFFFFFFF)
        await wr(dut, BASE + 12, s >> 32)
        await wr(dut, BASE + 16, n_ops)
        await wr(dut, BASE + 20, 0)
        await wr(dut, BASE + 0x18, rare)
        await wr(dut, BASE + 4, 1)
        for k in range(n_ops * 5 + 100):
            if k == n_ops * 2:                         # a checkpoint in the middle of the run
                await wr(dut, BASE + 4, 4)
            await RisingEdge(dut.clk)
            if int(dut.u_soak.done.value):
                break
        await Timer(1, "ns")
        assert int(dut.u_soak.done.value), f"seed {s}: not done"
        sig = await rd(dut, BASE + 0x20)
        ops = await rd(dut, BASE + 0x24)
        snap = [(await rd(dut, BASE + 0x34)) | ((await rd(dut, BASE + 0x38)) << 32), await rd(dut, BASE + 0x30)]
        out[str(s)] = {"sig": sig, "ops": ops, "snap": snap, "trace": [list(t) for t in trace]}
        assert ops == n_ops, (ops, n_ops)
    with open(os.environ["SOAK_OUT"], "w") as f:
        json.dump(out, f)
