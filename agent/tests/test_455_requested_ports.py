"""Brief 455: a request that fixes its own port names. The Designer is told the top has exactly those ports; FDA-CON-7 refused every one that is not a board name, so stage 1
could not pass (one live run, four visits, nothing the Designer could change)."""

from pathlib import Path

from agent.core import constraints as con

BOARD = Path(__file__).resolve().parents[2] / "boards" / "nexys_a7_100t"
PORTS = ["rst_n", "rx", "kind[0]", "kind[1]", "LED0", "mine"]
SPEC = {"ports": [{"name": n, "direction": "input"} for n in ("rst_n", "rx", "kind", "LED0", "mine")]}
REQUEST = "| `rst_n` | in |\n| `rx` | in |\n| `kind[1:0]` | in |\n`LED0` shows the ready flag. The word mine is not a port name here."
PIN = {"rst_n": "C12", "rx": "C4", "kind[0]": "D18", "kind[1]": "E18", "LED0": "H17", "mine": "C17"}


def refused(request: str, pins: dict = PIN, std: str = "LVCMOS33") -> dict[str, str]:
    xdc = "\n".join(f"set_property -dict {{ PACKAGE_PIN {pins[p]}  IOSTANDARD {std} }} [get_ports {{ {p} }}];" for p in PORTS)
    req = con.requested_port_names(SPEC, request)
    out: dict[str, str] = {}
    for f in con.check_xdc(xdc, BOARD, spec_ports=con.spec_port_names(SPEC), requested=req):
        out[PORTS[f["line"] - 1]] = f["rule"]
    return out


def test_names_the_request_fixes_are_accepted_and_the_others_are_not() -> None:
    assert refused(REQUEST) == {"LED0": "FDA-CON-7", "mine": "FDA-CON-7"}       # a near miss of LED[0], and a name only spec.yaml has


def test_a_request_that_fixes_no_name_is_judged_as_before() -> None:
    assert set(refused("A reader with a reset and an input.")) == set(PORTS)


def test_a_requested_port_is_still_checked_by_pin() -> None:
    assert refused(REQUEST, {**PIN, "rx": "A2"})["rx"] == "FDA-CON-4"            # not a pin of the board
    assert refused(REQUEST, std="LVCMOS18")["rx"] == "FDA-CON-3"
