"""Brief 250 (Bhasker and Chadha 2009, ch. 7, 8, 10): three constraint rules the book's STA practice adds to FDA-CON-10.

- FDA-CON-16 a clock created on a register's Q pin: a divided or toggled clock is a generated clock of its source (section 7.3).
- FDA-CON-17 a false path whose reason is that the path is sampled at a known time: that is a multicycle path (sections 8.4, 10.11).
- FDA-CON-18 a multicycle path between two clocks of different period that says neither -start nor -end (section 8.8).
"""

from __future__ import annotations

from pathlib import Path

from agent.core import constraints as con

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / "boards" / "nexys_a7_100t"
NEW = ("FDA-CON-16", "FDA-CON-17", "FDA-CON-18")


def rules(text: str) -> list[str]:
    return [x["rule"] for x in con.check_xdc(text, BOARD) if x["rule"] in NEW]


CLK = "create_clock -name sys -period 10.000 [get_ports CLK100MHZ]\n"


def test_create_clock_on_a_register_output_is_a_generated_clock() -> None:
    assert rules(CLK + "create_clock -name div2 -period 20.000 [get_pins u_div/div_reg/Q]\n") == ["FDA-CON-16"]
    assert rules(CLK + "create_clock -name div2 -period 20.000 [get_pins {u_div/div_reg[0]/Q}]\n") == ["FDA-CON-16"]
    # the generated clock the rule asks for, and the hard-block outputs that have no source clock in the design
    assert rules(CLK + "create_generated_clock -name div2 -source [get_ports CLK100MHZ] -divide_by 2 [get_pins u_div/div_reg/Q]\n") == []
    assert rules(CLK + "create_clock -name tck -period 33.333 [get_pins u_jtag/u_bscan/INTERNAL_TCK]\n") == []
    assert rules("create_clock -name pl_clk0 -period 10.000 [get_pins u_ps/pl_clk0]\n") == []
    assert rules(CLK + "# a commented line: create_clock -name x -period 4 [get_pins a_reg/Q]\n") == []


FP = "set_false_path -from [get_cells cfg_reg[*]] -to [get_cells p_reg[*]]\n"


def test_false_path_with_a_sampled_every_n_reason_is_a_multicycle() -> None:
    assert rules("# cfg_reg changes once in a while and p_reg samples it every 8 clocks\n" + FP) == ["FDA-CON-17"]
    assert rules("# cfg_reg is stable for 16 cycles before p_reg samples it\n" + FP) == ["FDA-CON-17"]
    assert rules("# one in 4 clocks the enable lets cfg_reg through\n" + FP) == ["FDA-CON-17"]
    # the reasons that make a false path right: a crossing behind a synchroniser, a static or asynchronous input
    assert rules("# cfg_reg crosses into p_reg through a two-flop synchroniser\n" + FP) == []
    assert rules("# the switches are static inputs, sampled every few clocks by the debouncer\n" + FP) == []
    assert rules("# asynchronous button, sampled every 8 clocks by the synchroniser\n" + FP) == []
    assert rules("# no timing relationship\n" + FP) == []
    # a slow output port with its placeholder delay: the house rule, not a missed multicycle
    assert rules("# the SPI outputs change every 50 clocks, all from registers\nset_false_path -to [get_ports {ACL_SCLK ACL_MOSI}]\n") == []
    assert rules("# the outputs change every 868 clocks\nset_false_path -to $slow_out\n") == []
    assert rules(FP) == []                                               # no comment: FDA-CON-5's finding, not this rule's


def test_multicycle_between_clocks_of_different_period_names_its_edge() -> None:
    c = "create_clock -name fast -period 5.000 [get_ports CLK100MHZ]\ncreate_clock -name slow -period 20.000 -add [get_ports CLK100MHZ]\n"
    mc = "# data loads on the enable, one in 4\nset_multicycle_path 4 -setup -from [get_clocks fast] -to [get_clocks slow]%s\n"
    hold = "set_multicycle_path 3 -hold -from [get_clocks fast] -to [get_clocks slow]%s\n"
    assert rules(c + mc % "" + hold % "") == ["FDA-CON-18", "FDA-CON-18"]      # one finding per line
    assert rules(c + mc % " -start" + hold % " -start") == []
    assert rules(c + mc % " -end" + hold % " -end") == []
    # the hold line has the same duty: a hold multicycle with neither is also ambiguous
    assert rules(c + mc % " -start" + hold % "") == ["FDA-CON-18"]
    # equal periods: -start and -end count the same cycles
    same = "create_clock -name a -period 10.000 [get_ports CLK100MHZ]\ncreate_clock -name b -period 10.000 -add [get_ports CLK100MHZ]\n"
    assert rules(same + "# data loads on the enable, one in 2\nset_multicycle_path 2 -setup -from [get_clocks a] -to [get_clocks b]\n"
                 "set_multicycle_path 1 -hold -from [get_clocks a] -to [get_clocks b]\n") == []
    # a clock whose period the file does not state, and a path that is not clock to clock: not judged
    assert rules(c + "# loads on the enable, one in 2\nset_multicycle_path 2 -setup -from [get_clocks fast] -to [get_clocks other]\n"
                 "set_multicycle_path 1 -hold -from [get_clocks fast] -to [get_clocks other]\n") == []
    assert rules(c + "# loads on the enable, one in 2\nset_multicycle_path 2 -setup -from [get_cells a_reg] -to [get_cells p_reg]\n"
                 "set_multicycle_path 1 -hold -from [get_cells a_reg] -to [get_cells p_reg]\n") == []
