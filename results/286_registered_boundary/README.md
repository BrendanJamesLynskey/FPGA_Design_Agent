# Brief 286: registered-boundary variants for blocks whose worst path is at a port

Plain headline: **registering the ports of 8 IP-library blocks (37 paired rows) raises the timed Fmax by more than 3 % in 20 rows (median change +4.9 %, range -6.7 % to +28.0 %), and 8 rows that missed their clock now meet it; it did not help in the other 17 rows, where the next-worst path is the reset port, a handshake port that cannot be registered, or a path inside the block.** Of the 24 rows the selection rule named that were reached, 14 reach the figure measured before the boundary was timed (within 3 %) and 16 have a register-to-register worst path. Three blocks of the rule (ipv4_udp_tx, eth_mac_rgmii, sg_dma) have no variant yet; see Known gaps. One part per file, one placement per row, an assumed boundary budget, no board.

## Setup

- Pre-registration: [PREREG.md](PREREG.md), committed before any Vivado run. The selection rule (`select.py`) names 29 rows in 11 blocks; the variant per block is in the PREREG table.
- Vivado 2026.1, one thread, place and route, through `python -m flow.ipchar <block> [--part <part>] --only <registered variants>`; each file's own `clock_ns` and the same points as the existing rows; `FDA_OOC_IO_DELAY_FRAC` 0.25 (default), `FDA_OOC_IO_REF` insertion, `FDA_OOC_CLK_SRC` default. Existing rows were not touched (the file's `date` and `version` fields move).
- Each variant is a named variant (the `IMPL`/`RAM` value with `_reg`, or `reg_in`, `reg_cfg`): one flip-flop per registered input bit, the default behaviour unchanged, the bench and the seeded faults run at both settings. What each one registers, its latency and the behaviour a user could guess wrong are in `docs/ip_variants.md` section 5 and in each entry's README.
- Comparison: the registered row against the existing variant's row at the same point (`records/rows.json`, `score.py`). "Pre-283 Fmax" is the existing row's `before_boundary` figure. A change under 3 % is placement spread (brief 283's control: median 1.6 % on the Artix-7), not an effect.

## Result by row

| Block (part) | Point | Variant | Fmax base / registered (MHz) | Change | Pre-283 Fmax | LUT base / reg | FF base / reg | Latency | Registered worst path | Meets clock |
|---|---|---|---|---|---|---|---|---|---|---|
| arp_responder (Artix-7 xc7a100t-1) | CACHE_N 4 | reg_in | 126.0 / 156.0 | +23.8 % | 151.2 | 514 / 515 | 959 / 1084 | +2 | none | yes -> yes |
| arp_responder (Artix-7 xc7a100t-1) | CACHE_N 16 | reg_in | 120.3 / 137.2 | +14.0 % | 127.3 | 1127 / 1125 | 1939 / 2064 | +2 | none | no -> yes |
| arp_responder (Kria K26 -2LV) | CACHE_N 4 | reg_in | 211.9 / 201.0 | -5.1 % | 288.0 | 514 / 513 | 959 / 1084 | +2 | none | yes -> yes |
| arp_responder (Kria K26 -2LV) | CACHE_N 16 | reg_in | 187.3 / 174.8 | -6.7 % | 227.8 | 1124 / 1123 | 1939 / 2064 | +2 | input | yes -> yes |
| crc32_step (Artix-7 xc7a100t-1) | default | word_reg | 221.0 / 282.9 | +28.0 % | None | 95 / 99 | 33 / 98 | 1 -> 2 | none | no -> yes |
| crc32_step (Artix-7 xc7a100t-1) | default | byte_reg | 253.0 / 298.9 | +18.1 % | 289.9 | 98 / 97 | 92 / 157 | 4 -> 5 | none | yes -> yes |
| dds_awg (Artix-7 xc7a100t-1) | LUT_W 8 | bram_reg | 180.1 / 196.7 | +9.2 % | 183.4 | 133 / 135 | 49 / 88 | 1 -> 2 | none | no -> no |
| dds_awg (Artix-7 xc7a100t-1) | LUT_W 12 | bram_reg | 173.9 / 194.3 | +11.7 % | 186.8 | 137 / 136 | 49 / 88 | 1 -> 2 | none | no -> no |
| dds_awg (Artix-7 xc7a100t-1) | LUT_W 8 | lut_reg | 195.4 / 216.2 | +10.6 % | 203.6 | 171 / 172 | 56 / 95 | 1 -> 2 | none | no -> no |
| dds_awg (Artix-7 xc7a100t-1) | LUT_W 12 | lut_reg | 147.7 / 154.9 | +4.9 % | 148.3 | 871 / 871 | 100 / 139 | 1 -> 2 | none | no -> no |
| fir (Artix-7 xc7a100t-1) | TAPS 64 | dsp_bram_reg | 241.1 / 266.2 | +10.4 % | 272.2 | 287 / 293 | 464 / 492 | 26 -> 27 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 16 | dsp_bram_reg | 241.1 / 255.8 | +6.1 % | 267.1 | 361 / 369 | 563 / 599 | 14 -> 15 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 32 | dsp_bram_reg | 238.8 / 266.3 | +11.5 % | 263.4 | 378 / 388 | 576 / 612 | 18 -> 19 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 64 | dist_ram_reg | 231.7 / 263.5 | +13.7 % | 269.3 | 352 / 355 | 464 / 492 | 26 -> 27 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 16 | dist_ram_reg | 227.2 / 267.7 | +17.8 % | 275.3 | 449 / 457 | 563 / 599 | 14 -> 15 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 32 | dist_ram_reg | 244.2 / 263.7 | +8.0 % | 269.5 | 467 / 474 | 576 / 612 | 18 -> 19 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 64 | serial_reg | 244.2 / 243.4 | -0.3 % | 307.5 | 196 / 196 | 237 / 265 | 72 -> 73 | input | no -> no |
| fir (Artix-7 xc7a100t-1) | TAPS 16 | serial_reg | 243.6 / 240.6 | -1.2 % | 284.3 | 182 / 186 | 269 / 305 | 24 -> 25 | input | no -> no |
| fir (Artix-7 xc7a100t-1) | TAPS 32 | serial_reg | 237.6 / 238.2 | +0.3 % | 292.0 | 192 / 195 | 279 / 315 | 40 -> 41 | input | no -> no |
| icmp_echo (Artix-7 xc7a100t-1) | BUF_BYTES 2048 | bram_reg | 138.2 / 139.6 | +1.0 % | 138.2 | 378 / 379 | 497 / 577 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Artix-7 xc7a100t-1) | BUF_BYTES 16384 | bram_reg | 128.0 / 137.8 | +7.7 % | 138.6 | 382 / 382 | 497 / 577 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Artix-7 xc7a100t-1) | BUF_BYTES 2048 | lutram_reg | 125.7 / 127.8 | +1.7 % | 130.0 | 885 / 888 | 509 / 589 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Artix-7 xc7a100t-1) | BUF_BYTES 16384 | lutram_reg | 109.6 / 102.4 | -6.6 % | 104.0 | 4406 / 4401 | 556 / 635 | 5 -> 5 | none | no -> no |
| icmp_echo (Kria K26 -2LV) | BUF_BYTES 2048 | bram_reg | 236.2 / 277.2 | +17.4 % | 236.1 | 397 / 395 | 497 / 577 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Kria K26 -2LV) | BUF_BYTES 16384 | bram_reg | 228.3 / 249.1 | +9.1 % | 258.5 | 411 / 413 | 497 / 577 | 5 -> 5 | input | yes -> yes |
| icmp_echo (Kria K26 -2LV) | BUF_BYTES 2048 | lutram_reg | 244.7 / 240.7 | -1.6 % | 235.5 | 823 / 823 | 507 / 587 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Kria K26 -2LV) | BUF_BYTES 16384 | lutram_reg | 163.5 / 179.9 | +10.0 % | 163.3 | 3859 / 3861 | 551 / 631 | 5 -> 5 | none | yes -> yes |
| igmp_join (Artix-7 xc7a100t-1) | N_GROUPS 4 | reg_in | 128.3 / 128.3 | +0.0 % | 128.2 | 1010 / 695 | 568 / 502 | +3 | none | yes -> yes |
| igmp_join (Artix-7 xc7a100t-1) | N_GROUPS 8 | reg_in | 127.6 / 125.1 | -2.0 % | 127.7 | 1514 / 1519 | 661 / 1016 | +3 | none | yes -> yes |
| igmp_join (Kria K26 -2LV) | N_GROUPS 4 | reg_in | 228.0 / 246.1 | +7.9 % | 237.7 | 1024 / 1021 | 568 / 791 | +3 | none | yes -> yes |
| igmp_join (Kria K26 -2LV) | N_GROUPS 8 | reg_in | 225.7 / 217.5 | -3.6 % | 232.1 | 1502 / 1502 | 661 / 1016 | +3 | none | yes -> yes |
| ipv4_udp_rx (Artix-7 xc7a100t-1) | N_PORTS 4 | reg_cfg | 132.0 / 130.1 | -1.4 % | 133.6 | 468 / 467 | 573 / 673 | +6 | none | yes -> yes |
| ipv4_udp_rx (Artix-7 xc7a100t-1) | N_PORTS 8 | reg_cfg | 127.3 / 133.4 | +4.8 % | 132.6 | 508 / 508 | 576 / 744 | +6 | none | yes -> yes |
| ipv4_udp_rx (Kria K26 -2LV) | N_PORTS 4 | reg_cfg | 225.4 / 213.1 | -5.5 % | 243.7 | 447 / 447 | 573 / 673 | +6 | input | yes -> yes |
| ipv4_udp_rx (Kria K26 -2LV) | N_PORTS 8 | reg_cfg | 210.5 / 201.7 | -4.2 % | 215.5 | 487 / 486 | 576 / 744 | +6 | input | yes -> yes |
| mdio_master (Artix-7 xc7a100t-1) | DIV 2 | reg_in | 262.9 / 264.6 | +0.6 % | 284.7 | 101 / 104 | 167 / 196 | +2 | input | yes -> yes |
| mdio_master (Artix-7 xc7a100t-1) | DIV 32 | reg_in | 269.8 / 274.2 | +1.6 % | 306.6 | 99 / 98 | 162 / 191 | +2 | input | yes -> yes |

Latency: a pair of numbers is the declared latency of the base and the registered variant (clocks); `+N` is the registered variant's own declared figure, where the base entry declared none.

## Where it helped

arp_responder reg_in (Artix-7, CACHE_N 4) +23.8 %; arp_responder reg_in (Artix-7, CACHE_N 16) +14.0 %; crc32_step word_reg (Artix-7) +28.0 %; crc32_step byte_reg (Artix-7) +18.1 %; dds_awg bram_reg (Artix-7, LUT_W 8) +9.2 %; dds_awg bram_reg (Artix-7, LUT_W 12) +11.7 %; dds_awg lut_reg (Artix-7, LUT_W 8) +10.6 %; dds_awg lut_reg (Artix-7, LUT_W 12) +4.9 %; fir dsp_bram_reg (Artix-7, TAPS 64) +10.4 %; fir dsp_bram_reg (Artix-7, TAPS 16) +6.1 %; fir dsp_bram_reg (Artix-7, TAPS 32) +11.5 %; fir dist_ram_reg (Artix-7, TAPS 64) +13.7 %; fir dist_ram_reg (Artix-7, TAPS 16) +17.8 %; fir dist_ram_reg (Artix-7, TAPS 32) +8.0 %; icmp_echo bram_reg (Artix-7, BUF_BYTES 16384) +7.7 %; icmp_echo bram_reg (K26, BUF_BYTES 2048) +17.4 %; icmp_echo bram_reg (K26, BUF_BYTES 16384) +9.1 %; icmp_echo lutram_reg (K26, BUF_BYTES 16384) +10.0 %; igmp_join reg_in (K26, N_GROUPS 4) +7.9 %; ipv4_udp_rx reg_cfg (Artix-7, N_PORTS 8) +4.8 %.

## Where it did not help, and why

- Within the spread (3 % or less either way): fir serial_reg (Artix-7, TAPS 64) -0.3 %; fir serial_reg (Artix-7, TAPS 16) -1.2 %; fir serial_reg (Artix-7, TAPS 32) +0.3 %; icmp_echo bram_reg (Artix-7, BUF_BYTES 2048) +1.0 %; icmp_echo lutram_reg (Artix-7, BUF_BYTES 2048) +1.7 %; icmp_echo lutram_reg (K26, BUF_BYTES 2048) -1.6 %; igmp_join reg_in (Artix-7, N_GROUPS 4) +0.0 %; igmp_join reg_in (Artix-7, N_GROUPS 8) -2.0 %; ipv4_udp_rx reg_cfg (Artix-7, N_PORTS 4) -1.4 %; mdio_master reg_in (Artix-7, DIV 2) +0.6 %; mdio_master reg_in (Artix-7, DIV 32) +1.6 %.
- Lower than the base row by more than 3 %: arp_responder reg_in (K26, CACHE_N 4) -5.1 %; arp_responder reg_in (K26, CACHE_N 16) -6.7 %; icmp_echo lutram_reg (Artix-7, BUF_BYTES 16384) -6.6 %; igmp_join reg_in (K26, N_GROUPS 8) -3.6 %; ipv4_udp_rx reg_cfg (K26, N_PORTS 4) -5.5 %; ipv4_udp_rx reg_cfg (K26, N_PORTS 8) -4.2 %.
- Reading the registered rows' worst path (`build/` reports of the runs, summarised in the `Registered worst path` column): arp_responder on the K26 and mdio_master are limited by the **reset port**, which fans out to every register through a clock-enable or reset pin and carries the same quarter-period input delay; registering `rst` inside the block is the next variant to try and is not in this brief. The `fir` `serial_reg` rows still have a path from an input port (the handshake input `m_ready` cannot be registered by a plain flip-flop). On the K26 the 8 ns target is far from the part's speed, so the Fmax read from slack is an extrapolation and moves with placement; the K26 rows that lose 4 to 7 % are inside a few tenths of a nanosecond of slack.
- The lookup does not recommend a variant that was not measured to reach the asked clock: `flow/tests/test_286_registered_boundary.py` shows the recommendation for arp_responder with 16 entries at 8 ns on the Artix-7 (reg_in only), the order for crc32_step at 3.6 ns, and no recommendation for arp_responder on the K26 at 5 ns.

## Cost

Median extra flip-flops over the paired rows: 79; median extra LUTs: 0. The latency cost is one clock where the base entry declares an input-to-output latency (crc32_step, arp_responder, mdio_master, fir, dds_awg); igmp_join, ipv4_udp_rx and icmp_echo keep their declared latency because only a pick, a configuration or an address is registered (a join, a verdict or a configuration change is seen one clock later).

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
