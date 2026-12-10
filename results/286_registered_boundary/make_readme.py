#!/usr/bin/env python3
"""Brief 286: write results/286_registered_boundary/README.md from records/*.json (score.py writes those). No typed result numbers."""
from __future__ import annotations

import json
from pathlib import Path

D = Path("results/286_registered_boundary")
S = json.loads((D / "records/summary.json").read_text())
R = json.loads((D / "records/rows.json").read_text())
SEL = [r for r in R if r.get("base_lost_pct", 0) < -3]
helped = [r for r in R if r["gain_pct"] > 3]
flat = [r for r in R if -3 <= r["gain_pct"] <= 3]
worse = [r for r in R if r["gain_pct"] < -3]


def name(r):
    pt = ", ".join(f"{k} {v}" for k, v in r["params"].items() if k in ("CACHE_N", "DIV", "TAPS", "LUT_W", "N_GROUPS", "N_PORTS", "BUF_BYTES"))
    part = {"xc7a100tcsg324-1": "Artix-7", "xck26-sfvc784-2LV-c": "K26"}.get(r["part"], r["part"])
    return f"{r['block']} {r['reg_variant']} ({part}{', ' + pt if pt else ''})"


def lst(rows):
    return "; ".join(f"{name(r)} {r['gain_pct']:+.1f} %" for r in rows) or "none"


blocks = sorted({r["block"] for r in R})
L = [f"""# Brief 286: registered-boundary variants for blocks whose worst path is at a port

Plain headline: **registering the ports of {S['blocks']} IP-library blocks ({S['rows']} paired rows) raises the timed Fmax by more than 3 % in {S['rows_gain_gt_3pct']} rows (median change {S['gain_median_pct']:+.1f} %, range {S['gain_min_pct']:+.1f} % to {S['gain_max_pct']:+.1f} %), and {S['rows_missed_to_met']} rows that missed their clock now meet it; it did not help in the other {S['rows_gain_le_3pct']} rows, where the next-worst path is the reset port, a handshake port that cannot be registered, or a path inside the block.** Of the {S['selected_rows_measured']} rows the selection rule named that were reached, {S['selected_recover_before']} reach the figure measured before the boundary was timed (within 3 %) and {S['selected_reg_worst_path_none']} have a register-to-register worst path. Three blocks of the rule (ipv4_udp_tx, eth_mac_rgmii, sg_dma) have no variant yet; see Known gaps. One part per file, one placement per row, an assumed boundary budget, no board.

## Setup

- Pre-registration: [PREREG.md](PREREG.md), committed before any Vivado run. The selection rule (`select.py`) names 29 rows in 11 blocks; the variant per block is in the PREREG table.
- Vivado 2026.1, one thread, place and route, through `python -m flow.ipchar <block> [--part <part>] --only <registered variants>`; each file's own `clock_ns` and the same points as the existing rows; `FDA_OOC_IO_DELAY_FRAC` 0.25 (default), `FDA_OOC_IO_REF` insertion, `FDA_OOC_CLK_SRC` default. Existing rows were not touched (the file's `date` and `version` fields move).
- Each variant is a named variant (the `IMPL`/`RAM` value with `_reg`, or `reg_in`, `reg_cfg`): one flip-flop per registered input bit, the default behaviour unchanged, the bench and the seeded faults run at both settings. What each one registers, its latency and the behaviour a user could guess wrong are in `docs/ip_variants.md` section 5 and in each entry's README.
- Comparison: the registered row against the existing variant's row at the same point (`records/rows.json`, `score.py`). "Pre-283 Fmax" is the existing row's `before_boundary` figure. A change under 3 % is placement spread (brief 283's control: median 1.6 % on the Artix-7), not an effect.

## Result by row

{(D / 'records/table.md').read_text()}
Latency: a pair of numbers is the declared latency of the base and the registered variant (clocks); `+N` is the registered variant's own declared figure, where the base entry declared none.

## Where it helped

{lst(helped)}.

## Where it did not help, and why

- Within the spread (3 % or less either way): {lst(flat)}.
- Lower than the base row by more than 3 %: {lst(worse)}.
- Reading the registered rows' worst path (`build/` reports of the runs, summarised in the `Registered worst path` column): arp_responder on the K26 and mdio_master are limited by the **reset port**, which fans out to every register through a clock-enable or reset pin and carries the same quarter-period input delay; registering `rst` inside the block is the next variant to try and is not in this brief. The `fir` `serial_reg` rows still have a path from an input port (the handshake input `m_ready` cannot be registered by a plain flip-flop). On the K26 the 8 ns target is far from the part's speed, so the Fmax read from slack is an extrapolation and moves with placement; the K26 rows that lose 4 to 7 % are inside a few tenths of a nanosecond of slack.
- The lookup does not recommend a variant that was not measured to reach the asked clock: `flow/tests/test_286_registered_boundary.py` shows the recommendation for arp_responder with 16 entries at 8 ns on the Artix-7 (reg_in only), the order for crc32_step at 3.6 ns, and no recommendation for arp_responder on the K26 at 5 ns.

## Cost

Median extra flip-flops over the paired rows: {S['extra_ff_median']}; median extra LUTs: {S['extra_lut_median']}. The latency cost is one clock where the base entry declares an input-to-output latency (crc32_step, arp_responder, mdio_master, fir, dds_awg); igmp_join, ipv4_udp_rx and icmp_echo keep their declared latency because only a pick, a configuration or an address is registered (a join, a verdict or a configuration change is seen one clock later).

## Known gaps and limits

- **Not done: ipv4_udp_tx, eth_mac_rgmii, sg_dma** (rows of the selection rule: ipv4_udp_tx K26 bram and lutram, eth_mac_rgmii Artix-7 four rows, sg_dma K26 one row). Their worst path is a stream handshake (`s_axis_tvalid` into the buffer enable), a `gmii` output, or a registered-output cone that needs a skid buffer rather than a plain register; a protocol-correct design and bench for each was not reached in this brief (scope and time). They are reported as not run, not dropped.
- The variants register only the ports named in each entry; **the reset port is not registered** (see above), and a handshake input (`m_axis_tready`, `m_ready`) is never registered by a plain flip-flop.
- One part per file, one placement per row, no repeat run: a gain or loss under about 3 % is not an effect. The boundary budget is assumed (a quarter of the period), not a measured parent.
- `latency` and `ii` in `ip.yaml` for igmp_join, ipv4_udp_rx and icmp_echo are the figures the entries already declared (pick to frame, frame to reply, a byte a clock), not a port-to-port figure.
- Benches changed beyond parameterisation (each is a defect found, applied to every variant): `igmp_cocotb.py` waited UNSOL_TICKS + 2 ticks but asserted a bound that is longer (it passed on the random draws the base variant made); `adv_igmp.py` measured the end of the report frame against a bound on its start. The `fir` bench cannot offer a sample in the same clock as `c_valid` for the registered variants (documented), and its II check allows the first gap of 2 clocks for them.
- The formal checks (SymbiYosys, run in CI) were written for the base variants and are unchanged; no registered variant has a formal check. Seeded faults for the registered code are listed in each entry's `faults.yaml`; the fault for `fir` that lets a sample in while `c_valid` is held turned out to hang the bench instead of failing it and was removed (unreviewed after fixes).
- The mdio_master and arp_responder rows on the K26 were measured here with no clock-buffer model (insertion about 0.04 ns). Brief 292 re-measured all 10 registered-variant K26 rows with the buffer modelled; those figures, and how the registered-over-base reading changes, are in [results/292_k26_remeasure](../292_k26_remeasure/README.md). The char files now hold the new figures and keep these in `before_clock_source`.

## Records

- `records/rows.json`: every paired row. `records/summary.json`: the counts above. `records/table.md`: the table above.
- `ip_lib/<block>/char/<part>.json`: the new rows beside the old ones (rows of registered variants carry no `before_boundary`).
- `PREREG.md`, `select.py`, `score.py`, `make_readme.py`.

## Reproduce

Run each command from the repository root; the Vivado step needs a heavy slot and takes about ten minutes per block.

```
python results/286_registered_boundary/select.py                    # the selection rule
python -m flow.ipchar <block> [--part <part>] --only <variant>     # Vivado 2026.1, needs a heavy slot
python results/286_registered_boundary/score.py
python results/286_registered_boundary/make_readme.py
pytest flow/tests/test_286_registered_boundary.py
```
"""]
(D / "README.md").write_text("\n".join(L))
