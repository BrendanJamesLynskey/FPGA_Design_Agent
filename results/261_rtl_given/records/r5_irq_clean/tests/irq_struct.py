import cocotb
from cocotb.triggers import Timer


# req: REQ-18
@cocotb.test()
async def test_toplevel_irq_regs(dut):
    # the simulated top entity is irq_regs (VHDL-2008 sources are compiled by the flow)
    await Timer(1, unit="ns")
    assert str(dut._name) == "irq_regs"
