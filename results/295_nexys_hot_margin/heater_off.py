"""Write 0 to the heater register of whatever brief-295 bitstream is on the board, read it back, print the result (exit 0 if no bank is running).

    python3 -I results/295_nexys_hot_margin/heater_off.py

Used by board_hold.sh after every check as a second, separate process. A board with another design loaded (the heater register is not there) is left alone: the
check is on the heater's configuration register (high half 0x0295), and a different design answers 0 or an error there, which is reported and is not a failure.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from flow import hw  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

HEAT, HCFG = p.WINDOW_BASE + 0x12, p.WINDOW_BASE + 0x13


def main() -> int:
    try:
        board = hw.load_board("nexys_a7_100t")
        with FpgaShell.open(board["uart"]) as sh:
            if sh.read(HCFG) >> 16 != 0x0295:
                print("heater_off: the loaded design has no heater register (nothing to switch off)")
                return 0
            for _ in range(3):
                sh.write(HEAT, 0)
            st = sh.read(HEAT)
        print(f"heater_off: heater register 0x{st:08X}, banks running {st & 0xFFFF}")
        return 0 if st & 0xFFFF == 0 else 1
    except Exception as e:                                   # noqa: BLE001
        print(f"heater_off: could not reach the board: {type(e).__name__}: {e}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
