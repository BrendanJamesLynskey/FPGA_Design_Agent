# Pre-registration, brief 293: do the IP library's quoted Fmax figures hold on the Nexys A7?

Written 2026-12-07 before any build or board run. Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), the same part and
speed grade as the `ip_lib/<block>/char/xc7a100tcsg324-1.json` rows, so no grade difference needs correcting. Vivado 2026.1.
The quoted figures are the committed char rows of main at `f131586e2` (brief 283, boundary timed, one out-of-context run each at
a 4 ns or 8 ns target; Fmax = 1000 / (period - WNS), an estimate).

## Question

For each chosen library row: does the block give the right answer on the board at a clock at or just below its quoted Fmax, and
what happens at a clock about 10 % above it? A pass at a positive-slack clock supports the quoted figure. A fail at a clock whose
routed slack is not negative would show a gap in the characterisation (constraints, boundary or clocking).

## Rows (2 blocks, 4 rows)

The blocks are chosen from the library entries that have an xc7a100t char row and are not touched by PR #418 (which changes
`arp_responder`, `crc32_step`, `dds_awg`, `fir`, `icmp_echo`, `igmp_join`, `ipv4_udp_rx` and `mdio_master`). That leaves
`adc_histogram`, `ipv4_udp_tx` and `eth_mac_rgmii`; the last is left out because its worst path is on the RGMII output
ports, which the board's RMII PHY cannot exercise. All four rows below have a worst path of `none` (internal) in the char file,
so the quoted figure is not set by the out-of-context I/O budget. An earlier draft of this file listed `ipv4_udp_rx` as a
third block; it was replaced before any build or run, when the list of files PR #418 changes was re-read.

| Row | Block and variant | Parameters | Quoted Fmax (MHz) | Claim clock (MHz) | Stress clock (MHz) |
|---|---|---|---|---|---|
| `adcd` | `adc_histogram`, dist_ram | SAMP_W 12, BIN_W 6, CNT_W 16 | 181.4 | 180.000 (M 9, O 5) | 200.000 (M 6, O 3) |
| `adcb` | `adc_histogram`, bram | SAMP_W 12, BIN_W 6, CNT_W 16 | 155.3 | 150.000 (M 12, O 8) | 171.429 (M 12, O 7) |
| `utx` | `ipv4_udp_tx`, bram | MAX_PAYLOAD 1472, CSUM 1, TTL 64 | 150.2 | 150.000 (M 12, O 8) | 166.667 (M 10, O 6) |
| `utl` | `ipv4_udp_tx`, lutram | MAX_PAYLOAD 8972, CSUM 1, TTL 64 | 125.9 | 125.000 (M 10, O 8) | 137.500 (M 11, O 8) |

Clock rule, fixed before choosing: the MMCM takes the 100 MHz board clock with DIVCLK_DIVIDE 1, an integer CLKFBOUT_MULT
(VCO 600 to 1200 MHz) and an integer CLKOUT0_DIVIDE. The claim clock is the highest such frequency at or below the quoted Fmax.
The stress clock is the one nearest to 1.10 times the quoted Fmax (achieved ratios 1.103, 1.104, 1.110 and 1.092). The achieved
frequency is read back on the board from a gated edge counter (1 ms of the 100 MHz clock) and must be within 0.5 % of the
intended value, else the run is void, not a fail.

`utl` has the smallest quoted margin in the library (+0.059 ns at 8 ns, an estimate of 125.9 MHz), so it is the row most
likely to show a gap.

## Harness (the same for every row)

`designs/b293_nexys_fmax`: the board clock feeds the test shell (115200 baud UART) directly; an MMCM makes the test clock for
the block under test and its harness; control and results cross between the two domains through XPM clock-domain-crossing
macros (single-bit levels, and a quasi-static word set read only after `done`). Test-clock logic: a 32-bit Galois LFSR
(polynomial mask `0x80200003`, seed `0xC0DE1234`, re-seeded at every start), a per-block wrapper, and a signature register.
Every wrapper registers its inputs from the LFSR and its outputs into the signature, so the block's boundary is flop to flop.
The signature is `sig <= (sig << 1) ^ (sig[31] ? 0x04C11DB7 : 0) ^ d` for each word `d` the wrapper offers, with a count of
words; one LUT level, so the harness is not the slowest part.

- `adcd`, `adcb`: clear the histogram, then 2^21 cycles in which `s_valid` is high when `lfsr[3:0] != 0` and `s_data = lfsr[11:0]`;
  drain; read all 64 bins, then min, max, total and overflow into the signature. The counts (and so the signature) are also
  computed by an independent Python model of the LFSR and the histogram; it must equal the simulation signature.
- `utx`, `utl`: 2^20 cycles in which the harness sends datagrams of 1 to 32 payload bytes from the LFSR (destination MAC, IP and ports
  from the LFSR as well), with the output ready low for 1 cycle in 4 at random; every output byte, with its tlast, is folded.

Wrapper cycle counts and the 2^20/2^21 are the values above; the number of folded words per row is recorded in the simulation
reference. The harness does not stop on failure and does not print the expected signature on the board; the host compares.

## Reference and pass rule

The reference signature of each row is the signature of the same RTL (`designs/b293_nexys_fmax/rtl` plus the library files) in
Icarus Verilog, with the test clock driven directly, same seed and cycle count. It does not depend on the clock, so the claim
and stress point of a row share it. It is committed in `results/293_nexys_fmax_validation/reference.json` before the first board run.

One **run** is: a fresh SRAM load of the point's bitstream, then two starts of the test (the second after `done` was cleared).
A run **passes** when, for both starts: the signature and the word count equal the reference, `done` was seen, the MMCM's
`locked` was high, and the measured test clock was within 0.5 % of intended. The point's result is the number of passing runs
of 3. Runs are made by `flow/board_check.py <design> --runs 3`; the programming step keeps its own checks (device is the
xc7a100t by cable serial, build ID read back over JTAG and UART, power and Tj gates).

## What counts as the claim holding

For each row, with the routed WNS of the test clock (all paths of that clock, from the post-route timing summary of the same
bitstream; and the worst path through the block's hierarchy, reported separately):

| Claim clock | Result |
|---|---|
| WNS >= 0 and 3/3 runs pass | **Held** |
| WNS >= 0 and any run fails | **Gap in the characterisation**; explained in the report (the finding) |
| WNS < 0 | Not reproduced in this context (the block-alone estimate does not carry over to this placement); the board result is still reported |

| Stress clock | Meaning |
|---|---|
| WNS < 0 and a run fails | Expected, not a finding |
| WNS < 0 and 3/3 pass | Reported as margin: the tool's slack is conservative at this point (no claim made beyond that die, board and temperature) |
| WNS >= 0 and any run fails | Gap in the characterisation, explained in the report |
| WNS >= 0 and 3/3 pass | Held |

One build per point (default flow strategy, one routing). If a claim clock has WNS < 0 the row gets one added point at
the highest integer-MMCM clock at or below `1000 / (T - WNS)` of that build; it is recorded as an amendment below, as a choice
made after seeing a result. No other point is added or dropped after a result.

## Board and conditions

JTAG SRAM loads only, through `flow/program.py` inside `flow/board_check.py`, never flash. Wall power; the build's `report_power`
must pass the 2.0 W and 85 C gate (the harness is small, the gate is checked as always). Die temperature, VCCINT, VCCAUX and
VCCBRAM are read at every programming step by `program.tcl` (with the latched minimum and maximum) and judged against the
Artix-7 -1 recommended operating conditions; a run with a reading outside them is void and repeated. The XADC cannot see
nanosecond supply droop. One board hold at a time through `_handoff/nexys_board.lock`, under 30 minutes, released between
rows. What the board ran last is recorded in the README.

## Not claimed

Timing at other temperatures, voltage corners, speed grades or placements; this die is one sample (the board's, at room
temperature). A pass shows that these 3 loads worked on one die at one temperature; a slack-positive pass at the claim clock does
not change the characterisation process, which stays an estimate from one out-of-context run.

## Amendments

**Amendment 1, 2026-12-07 08:3x, before any board run.** The first two builds (`adcd` claim and stress, kept in
`records/first_builds/`) were made from the harness as first committed. Their flow gates, read after the builds, failed
`cdc_no_critical` (CDC-10: an AND of the button and the MMCM lock in front of the test clock's reset synchroniser), the
post-synthesis reset check (a LUT driving an asynchronous reset pin) and `exceptions_clean` (two `set_false_path` lines of the
design's XDC that the flow's own constraints duplicate). The harness was changed for those three reasons only: each asynchronous
reset input gets its own synchroniser and the two are combined in a flop; the two duplicate false-path lines were removed. The
timing of the first builds was seen before this change (claim clock `adcd`: WNS -0.108 ns on the test clock); it is reported
beside the rebuilt one in the README. All eight points were rebuilt from the changed harness; the reference signatures do not
depend on the reset structure (they are re-checked by the tests).

**Amendment 2, 2026-12-07 09:2x, after the first eight board holds.** In the amended-harness builds the claim clocks of `adcd`
(180 MHz, WNS -0.281 ns) and `adcb` (150 MHz, WNS -0.042 ns) had negative slack. As this file's rule says for that case, one point
was added to each row at the highest integer-MMCM clock at or below 1000 / (period - WNS) of that build: 171.3 MHz gives
166.667 MHz (M 10, O 6) for `adcd`; 149.0 MHz gives 142.857 MHz (M 10, O 7) for `adcb`. They are points `adcd_f` and `adcb_f` ("follow-up"),
built and run like the others. The eight pre-registered points had all passed on the board by then, so this addition did not depend on a board result;
it depended on the slack of the builds.

**Amendment 3, 2026-12-07 09:4x, after all ten points had passed 3 of 3 (including four with negative slack).** To see whether
this harness can fail at all, a positive control was added: `adcd` at 300 MHz (M 12, O 4; 1.65 times its quoted figure), point
`adcd_x`. It also passed 3 of 3 with WNS -2.268 ns. A second control, `adcd_y` at 400 MHz (M 12, O 3; 2.2 times, near the clock
buffer's limit) was added for the same reason and also passed 3 of 3 with WNS -3.247 ns. Neither is part of a claim; both are exploratory,
chosen after seeing results. The sensitivity of the signature to wrong answers was checked separately by seeded faults in simulation
(`sensitivity.py`).
