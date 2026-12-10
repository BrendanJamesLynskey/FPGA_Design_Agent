# Brief 293: do the IP library's quoted Fmax figures hold on the Nexys A7?

Plain headline: **no board run failed. Twelve loads of four library rows (`adc_histogram` dist_ram and bram, `ipv4_udp_tx` bram and
lutram) each gave the simulation's signature in 3 of 3 runs on the Nexys A7-100T, at clocks from 125 MHz up to 400 MHz, so nothing
the library quotes was contradicted. The test also could not find a limit: two controls at 300 and 400 MHz, with routed slack of
-2.268 and -3.247 ns, passed as well, so a board pass here does not confirm the tool's slack figure. The one place the quoted
figures did not carry over is the routed slack in the harness: for both `adc_histogram` rows the quoted clock itself had negative
slack (-0.281 and -0.042 ns), by 5.5 % and 4.0 % of the quoted Fmax.**

The part is `xc7a100tcsg324-1`, the same part and speed grade as the char rows, Vivado 2026.1, one Nexys A7-100T (the owner's), JTAG
SRAM loads only. The question, rows, clocks, stimulus, pass rule, and what counts as "held" were written first in
[PREREG.md](PREREG.md) (committed before any build) and are followed here; the three amendments, each made after seeing a result
and each said so, are at its end.

## Setup

- A harness around one library block ([designs/b293_nexys_fmax](../../designs/b293_nexys_fmax/README.md)): an MMCM makes the
  test clock from the 100 MHz board clock; a 32-bit LFSR with a fixed seed drives the block; every word the block returns is folded into
  a 32-bit signature; the board's UART shell reports the signature, the word count and a gated count of the test clock's edges.
- The reference signature is the same RTL's in Icarus Verilog at full length ([reference.json](reference.json)); for the two
  `adc_histogram` rows an independent Python model of the stimulus and the histogram gives the same signature.
- Ten points were pre-registered or added by rule (a claim clock, a stress clock about 10 % above the quote, and for the two `adc`
  rows a follow-up clock chosen from the build's own slack); two over-clock controls were added after all ten had passed.
- Each point is one build (default flow, one routing) and one board hold's three runs; one run is a fresh SRAM load and two starts of the test.

## Measured

Routed WNS is that of the test clock in the post-route timing summary of the programmed bitstream ([records/builds.json](records/builds.json),
the reports are in [records/builds](records/builds)). "In-context Fmax estimate" is 1000 / (period - WNS) of that one build; the quoted figure is the char
row's (181.4, 155.3, 150.2 and 125.9 MHz). Board columns are from [records/board](records/board).

| Row | Point | Test clock (MHz) | Routed WNS (ns) | In-context Fmax estimate (MHz) | Against quoted (%) | Board runs passed | Measured clock (kHz) | Signature | Reference |
|---|---|---|---|---|---|---|---|---|---|
| adcd | claim | 180.0 | -0.281 | 171.3 | -5.5 | 3 of 3 | 180000 | fd2cfb8b | fd2cfb8b |
| adcd | stress | 200.0 | -0.638 | 177.4 | -2.2 | 3 of 3 | 200000 | fd2cfb8b | fd2cfb8b |
| adcb | claim | 150.0 | -0.042 | 149.1 | -4.0 | 3 of 3 | 150000 | fd2cfb8b | fd2cfb8b |
| adcb | stress | 171.429 | -0.544 | 156.8 | 1.0 | 3 of 3 | 171428, 171429 | fd2cfb8b | fd2cfb8b |
| utx | claim | 150.0 | 0.093 | 152.1 | 1.3 | 3 of 3 | 150000 | 359516e9 | 359516e9 |
| utx | stress | 166.667 | 0.024 | 167.3 | 11.4 | 3 of 3 | 166666, 166667 | 359516e9 | 359516e9 |
| utl | claim | 125.0 | 0.13 | 127.1 | 0.9 | 3 of 3 | 125000 | 359516e9 | 359516e9 |
| utl | stress | 137.5 | -0.248 | 133.0 | 5.6 | 3 of 3 | 137500 | 359516e9 | 359516e9 |
| adcd | follow-up | 166.667 | 0.044 | 167.9 | -7.4 | 3 of 3 | 166666, 166667 | fd2cfb8b | fd2cfb8b |
| adcb | follow-up | 142.857 | 0.235 | 147.8 | -4.8 | 3 of 3 | 142857 | fd2cfb8b | fd2cfb8b |
| adcd | positive control | 300.0 | -2.268 | 178.5 | -1.6 | 3 of 3 | 300000 | fd2cfb8b | fd2cfb8b |
| adcd | positive control 2 | 400.0 | -3.247 | 174.0 | -4.1 | 3 of 3 | 400000 | fd2cfb8b | fd2cfb8b |

The same table is [records/summary.md](records/summary.md) (made by `summarise.py` from the two record sets).

Outcome by the pre-registered rule:

| Row | Claim clock | Stress clock |
|---|---|---|
| `adcd` (quoted 181.4) | WNS below 0 at 180 MHz: not reproduced in this context. Board 3 of 3. Follow-up at 166.667 MHz: WNS above 0, 3 of 3: held | WNS below 0, 3 of 3: reported as margin |
| `adcb` (quoted 155.3) | WNS below 0 at 150 MHz: not reproduced in this context. Board 3 of 3. Follow-up at 142.857 MHz: WNS above 0, 3 of 3: held | WNS below 0, 3 of 3: reported as margin |
| `utx` (quoted 150.2) | WNS above 0, 3 of 3: **held** | WNS above 0 (0.024 ns), 3 of 3: held |
| `utl` (quoted 125.9) | WNS above 0, 3 of 3: **held** | WNS below 0, 3 of 3: reported as margin |

No point had a failing run at a clock with non-negative slack, so there is no "gap in the characterisation" of the kind the brief
looks for. The `utx` stress clock is 11.4 % above the quoted figure and still has positive slack: the quoted figure there is below what the same
block reaches when the tool is asked for it, because Fmax from one run depends on the target (see below).

Other readings:

- **The Fmax estimate of one block moves with the clock it was asked for.** The in-context estimates of one row span 167.9 to 178.5 MHz
  (`adcd`, with its controls), 147.8 to 156.8 (`adcb`), 152.1 to 167.3 (`utx`) and 127.1 to 133.0 (`utl`).
  A single-run estimate (the library's, and each of these) is good to roughly 5 or 6 % of the figure.
- **The `adc_histogram` worst paths are in the block**: `d1_reg`/`bw_reg` to the bin RAM's write data (dist_ram, eight logic levels with four carries), and the block RAM's
  clock-to-output to its own write data (bram), not in the harness ([records/summary.json](records/summary.json), `worst_path_source`).
- **Conditions**: every programming step read the XADC: die temperature 30.4 to 33.0 C, VCCINT 1.005 to 1.006 V, all inside the Artix-7 -1 recommended
  operating conditions in every run (`inside_roc_all_runs`); the builds' `report_power` totals were 0.211 to 0.251 W with junction 43.8 to 44.6 C. The readings are at
  programming time; none were taken at the end of a run (a gap, below).
- **Seeded faults**: five single faults in the two blocks (a dropped forwarding path, a wrong increment, a reversed compare, a TTL
  and an identification fault) each changed the signature in simulation ([records/sensitivity.json](records/sensitivity.json)): the signature
  notices wrong answers. It says nothing about whether a late path produces a wrong answer on the board.
- **Flow gates**: the point builds pass every gate except `setup` where WNS is negative (`records/builds/<point>/gates.json`).

## Records

- [PREREG.md](PREREG.md): the pre-registration and its amendments.
- [reference.json](reference.json) and [reference.py](reference.py): the simulation signatures (Icarus Verilog 12.0) and the Python model check.
- [points.py](points.py): the twelve points and their clocks. [collect.py](collect.py), [summarise.py](summarise.py) make [records/builds.json](records/builds.json),
  [records/summary.json](records/summary.json) and [records/summary.md](records/summary.md); [records/builds](records/builds) holds each build's timing summary, worst setup path, power,
  utilisation, gates and manifest; [records/board](records/board) the board results (copies of `results/board_v2/<point>.json`).
- [records/first_builds](records/first_builds): the timing of the first two builds, from the harness before amendment 1.
- [sensitivity.py](sensitivity.py) and [records/sensitivity.json](records/sensitivity.json): the seeded faults.
- [board_row.sh](board_row.sh): one board hold (a row's points, three runs each, under the board lock).
- Bitstreams are not committed; their SHA-256 and build IDs are in `records/builds.json` and `records/summary.json`.

## Known gaps and limits

- One die, one board, one temperature (30 to 33 C die at programming). A pass does not say anything about other dice, other temperatures, voltage corners or other placements.
- The test did not fail anywhere, so it cannot say where the real limit is. At 300 and 400 MHz the dist_ram `adc_histogram` still gave the right signature
  with slack of -2.268 and -3.247 ns. Candidate reasons, none tested: the tool's slow-process corner is far more pessimistic than a die at 31 C; the failing path is
  exercised rarely or its late value is not captured wrongly; the block's measured clock check is itself (a counter) fast enough. Which one holds is open.
- Operating conditions were read at the start of each run (programming step) only, not at the end and not during the test.
- One build and one routing per point: a point's slack is one sample, with a spread of roughly 5 or 6 % of Fmax seen across the clocks of one row.
- The quoted figures come from out-of-context runs with an assumed boundary budget; the harness's boundary is flop to flop, so the two are not the same experiment and no boundary effect is separated here.
- `eth_mac_rgmii` (RGMII ports) and the blocks that PR #418 changes (`arp_responder`, `crc32_step`, `dds_awg`, `fir`, `icmp_echo`, `igmp_join`, `ipv4_udp_rx`,
  `mdio_master`) were not tested: two blocks, four rows. Their figures are not board-validated.
- The `utl` row at its claim clock has 0.13 ns of slack on its own harness; the other `ipv4_udp_tx` variants (8972-byte block RAM, 1472-byte LUT RAM) were not run.
- After the builds and board runs, CI asked for `SIM_ASSERT_CHK(1)` on the XPM macro instances (`rtl/nv_regs.sv`). That parameter only enables the macros' simulation checks and does not change synthesis, so the programmed bitstreams were not rebuilt; their build IDs in `records/builds.json` are those of the RTL before that edit.
- The first two builds (`adcd`) came from a harness with a reset structure that failed three flow gates; they are kept in `records/first_builds` and not used for any result.

## Reproduce

```
python3 results/293_nexys_fmax_validation/reference.py          # simulation signatures (about 4 minutes, no slot)
python3 results/293_nexys_fmax_validation/points.py gen         # writes designs/b293_pt_<row>_<kind>/ (git-ignored)
# per point (heavy slot, Vivado 2026.1, about 4 minutes each):
flow/run_vivado.sh designs/b293_pt_adcd_c base
# per row (board lock, JTAG SRAM only, about 3 minutes per point):
results/293_nexys_fmax_validation/board_row.sh adcd
python3 results/293_nexys_fmax_validation/collect.py && python3 results/293_nexys_fmax_validation/summarise.py
```

Kinds: `c` claim, `s` stress, `f` follow-up (`adcd`, `adcb` only), `x` and `y` controls (`adcd` only; run them with `board_row.sh adcd x`).
`board_row.sh` runs every kind whose directory exists, so build a row's points first. See the design's README for the harness.
