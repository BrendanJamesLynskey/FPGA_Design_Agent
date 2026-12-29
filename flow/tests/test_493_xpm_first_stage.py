"""Brief 493, mend 3: ``set_false_path -from`` the input ports over XPM synchronisers. UG949 recommends that line for an asynchronous input and UG974 asks for nothing more of
a macro with SRC_INPUT_REG 0; the row that failed the design was the flow's own copy of AMD's rule for the macro's first stage, which the design's line had made redundant."""
import pytest

from flow import exceptions_check as EC

HEAD = ("Exceptions Report\n\n"
        "Position  From            Through         To                                                                                Setup           Hold            Status                         \n"
        "--------  --------------  --------------  --------------------------------------------------------------------------------  --------------  --------------  -------------------------------\n")
#: Vivado 2026.1's own rows for one false path to eleven first stages: the list wraps, its first line pushes the last columns left, and one line is only spaces
WRAPPED = HEAD + (
    "6         *               *               [get_pins [list {u_spi_sync/syncstages_ff_reg[0][0]/D} \\  false           false           {status}$\n"
    "                                                    {u_spi_sync/s                                                                   \n"
    "                                          yncstages_ff_reg[0][1]/D} \\                                                               \n"
    "                                                                                                                                    \n"
    "                                                   {u_sw_sync/syncstages_ff_reg[0][0]/D}]]                                          \n"
    "\n")
ONE = "[get_pins [list {u_a/syncstages_ff_reg[0]/D} {g[1].u_b/syncstages_ff_reg[0][3]/D}]]"


def rows(status: str) -> list[dict]:
    return EC.parse_exceptions(WRAPPED.replace("{status}$", status.ljust(31)))


def test_a_wrapped_row_is_read_whole():
    r, = rows("Totally overridden path by FP 3")
    assert (r["Setup"], r["Hold"], r["Status"]) == ("false", "false", "Totally overridden path by FP 3") and r["To"].endswith("syncstages_ff_reg[0][0]/D}]]")


def test_the_flows_redundant_copy_is_information():
    r, = rows("Totally overridden path by FP 3")
    assert EC.is_flow_xpm_first_stage(r, 5, {6})


@pytest.mark.parametrize("change, last, ignored", [
    ({}, 6, set()),                                                                    # the design's own line
    ({}, 5, {3}),                                                                      # the false path over it is itself ignored
    ({"Status": "Totally overridden path by CG 4"}, 5, set()),                         # a clock group: a real change of what is timed
    ({"Status": "Totally overridden path by MCP 4"}, 5, set()),
    ({"Status": "Partially overridden path by FP 3"}, 5, set()),
    ({"Status": "Non-existent path"}, 5, set()),
    ({"From": "[get_ports a]"}, 5, set()),
    ({"Setup": "2"}, 5, set()),
    ({"To": "[get_pins [list {u_a/syncstages_ff_reg[0]/D} {u_b/data_reg/D}]]"}, 5, set()),        # any other pin in the list
    ({"To": "[get_pins [list {u_a/syncstages_ff_reg[1]/D}]]"}, 5, set()),                        # the second stage
    ({"To": "[get_cells {syncstages_ff_reg[0]}]"}, 5, set()),
])
def test_anything_else_still_fails(change, last, ignored):
    row = {"position": 6, "From": "*", "Through": "*", "To": ONE, "Setup": "false", "Hold": "false", "Status": "Totally overridden path by FP 3 - FP 5"}
    assert EC.is_flow_xpm_first_stage(row, 5, set()) and not EC.is_flow_xpm_first_stage({**row, **change}, last, ignored)
