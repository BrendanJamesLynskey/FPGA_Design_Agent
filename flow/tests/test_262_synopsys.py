"""Brief 262: VHDL that uses the IEEE Synopsys arithmetic packages (std_logic_unsigned and friends) lints and converts.

Older VHDL designs use these packages; GHDL refuses them without -fsynopsys, so every GHDL call of the flow passes it."""

from __future__ import annotations

import pytest

from flow import vhdl

needs_ghdl = pytest.mark.skipif(vhdl.ghdl_exe() is None, reason="GHDL not installed")

SRC = """library ieee;
use ieee.std_logic_1164.all;
use ieee.std_logic_unsigned.all;
entity cnt_syn is port (clk : in std_logic; q : out std_logic_vector(3 downto 0)); end;
architecture rtl of cnt_syn is signal c : std_logic_vector(3 downto 0) := (others => '0'); begin
  process (clk) begin if rising_edge(clk) then c <= c + 1; end if; end process;
  q <= c;
end;
"""


def test_every_ghdl_command_of_the_lint_passes_fsynopsys(tmp_path):
    f = tmp_path / "cnt_syn.vhd"
    f.write_text(SRC)
    cmds = vhdl.lint_argv([f], "cnt_syn", None, tmp_path / "wd")
    assert len(cmds) == 2 and all("-fsynopsys" in c for c in cmds)


@needs_ghdl
def test_synopsys_arithmetic_lints_and_converts(tmp_path):
    f = tmp_path / "cnt_syn.vhd"
    f.write_text(SRC)
    r = vhdl.lint([f], "cnt_syn", None, tmp_path / "wd", cwd=tmp_path)
    assert r["ok"], r["output"]
    net = vhdl.to_verilog([f], "cnt_syn", {}, tmp_path / "nl")
    assert net.is_file() and "module cnt_syn" in net.read_text()
