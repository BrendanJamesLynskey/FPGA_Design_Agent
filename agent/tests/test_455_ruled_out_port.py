"""Brief 455: a customer who writes "wait_out is pin D14, not UART_CTS" asks for no port UART_CTS. The omission gate read the name alone, and the Designer could only refuse
to add a port the request does not have."""

import pytest

from agent.graph.omission import ports_named

KNOWN = {"UART_CTS", "UART_RXD_OUT", "LED"}


@pytest.mark.parametrize("text", [
    "rx is pin C4 and tx is pin D4. wait_out is pin D14, which is Pmod JB pin 1, not UART_CTS (D3).",
    "Use the Pmod pin instead of `UART_CTS`.",
    "Drive JB[1] rather than the board's UART_CTS pin.",
])
def test_a_port_that_is_ruled_out_is_not_asked_for(text: str) -> None:
    assert ports_named(text, KNOWN) == []


@pytest.mark.parametrize("text,want", [
    ("wait_out goes to UART_CTS.", ["UART_CTS"]),
    ("Put tx on UART_RXD_OUT, not UART_CTS.", ["UART_RXD_OUT"]),
    ("Not UART_CTS alone: UART_CTS and UART_RXD_OUT are both driven.", ["UART_CTS", "UART_RXD_OUT"]),
    ("The FPGA must not leave UART_CTS floating.", ["UART_CTS"]),
])
def test_a_port_that_is_asked_for_still_counts(text: str, want: list[str]) -> None:
    assert ports_named(text, KNOWN) == want
