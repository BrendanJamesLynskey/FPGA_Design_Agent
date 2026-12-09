"""Writes records/predictions.json: the model's predictions of PREREG.md (made from the table of brief 304's records before any 306 build), and a copy of that table.

    python3 results/306_pad_charge/predictions.py

Run once, before the amendment that changed the model (PREREG.md, amendment 1); the file and the copy of the table (records/pad_charge_table_v1_from_304.json) are the model as pre-registered. The arms B and C
are in 304's records and in the table; D and E use the assumption H_slew (and H_drive for information), F is in the table.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from flow import pad_charge  # noqa: E402

SETTING = {"B": (4, "SLOW"), "C": (12, "FAST"), "D": (4, "FAST"), "E": (12, "SLOW"), "F": (12, "FAST")}


def main() -> None:
    out = {}
    for arm, (drive, slew) in SETTING.items():
        e = pad_charge.lookup("out", True, "LVCMOS33", drive, slew)
        out[arm] = {"drive_ma": drive, "slew": slew, "pad_ns_used": e["pad_ns"], "derived": e["derived"],
                    "tmin_ns": pad_charge.loop_tmin_ns(True, "LVCMOS33", drive, slew),
                    "predicted_h_slew_mhz": pad_charge.loop_fmax_mhz(True, "LVCMOS33", drive, slew),
                    "predicted_h_drive_mhz": pad_charge.loop_fmax_mhz(True, "LVCMOS33", drive, slew, assume="drive")}
    (HERE / "records").mkdir(exist_ok=True)
    (HERE / "records/predictions.json").write_text(json.dumps(out, indent=1) + "\n")
    shutil.copyfile(pad_charge.TABLE, HERE / "records/pad_charge_table_v1_from_304.json")
    print(json.dumps({k: (v["predicted_h_slew_mhz"], v["predicted_h_drive_mhz"]) for k, v in out.items()}))


if __name__ == "__main__":
    main()
