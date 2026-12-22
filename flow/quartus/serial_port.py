"""Choose the serial adapter of a board with no USB-UART of its own (brief 353: the DE10-Lite), by name only, never by search.

The bring-up writes to this port, so a wrong one would talk to another board. :func:`choose_port` refuses a port that is not named, not present, not a USB device,
recorded for another board in the local boards file (by path or by USB serial number), or behind a bridge chip that development boards carry themselves.
What it cannot tell: another board whose console is a single-channel bridge of the same kind as a loose adapter, when that board is not in the local boards file."""
from __future__ import annotations

import os
from typing import Any

#: USB IDs of bridges that sit on boards, not on loose adapters: never the DE10-Lite's.
BOARD_BRIDGES = {(0x0403, 0x6010): "an FT2232H (the JTAG and UART bridge of Digilent and AMD boards)", (0x0403, 0x6011): "an FT4232H (the bridge of AMD Kria and evaluation boards)",
                 (0x04B4, 0x0008): "the ZedBoard's own UART bridge"}


class PortError(Exception):
    pass


def list_ports() -> list[Any]:
    from serial.tools import list_ports as lp
    return list(lp.comports())


def _real(p: Any) -> str:
    return os.path.realpath(str(p))


def choose_port(name: str | None, board: str, ports: list[Any], boards: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """``{device, vid_pid, product}`` of the port called ``name`` or a PortError with the reason (no serial number in it)."""
    from flow.hw_discover import usb_serial
    if not name or not str(name).startswith("/dev/"):
        raise PortError("name the serial port of the adapter (`uart: /dev/...` in the board's local entry): it is never searched for")
    p = next((x for x in ports if _real(x.device) == _real(name)), None)
    if p is None:
        raise PortError("the named serial port is not present: is the USB-UART adapter plugged in?")
    for other, e in boards.items():
        if other == board or not isinstance(e, dict):
            continue
        serials = {str(s) for c in (e.get("cable_serial"), e.get("serial")) if c for s in (c, usb_serial(str(c)))}
        if (str(e.get("uart") or "").startswith("/dev/") and _real(e["uart"]) == _real(name)) or (p.serial_number and str(p.serial_number) in serials):
            raise PortError(f"the named serial port belongs to another board: {other}")
    if p.vid is None:
        raise PortError("the named serial port is not a USB adapter")
    if (p.vid, p.pid) in BOARD_BRIDGES:
        raise PortError(f"the named serial port is {BOARD_BRIDGES[(p.vid, p.pid)]}, which belongs to another board")
    if p.vid == 0x09FB:
        raise PortError("the named serial port is an Altera USB device, not a serial adapter")
    return {"device": str(name), "vid_pid": f"{p.vid:04x}:{p.pid:04x}", "product": p.product}
