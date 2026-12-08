# Pre-registration, brief 304: a registered boundary through a real pin, swept on the board

Written 2026-12-08 15:47 (stamped with `date`), before any build and before any board run. Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), Vivado 2026.1, the owner's one
board, JTAG SRAM loads only, never flash. Briefs 286 and 296 are the background: 296 put a library block's boundary on the same die, where it was the worst path in only one of
four builds, so the char flow's quarter-period boundary charge could not be compared with a measurement. Here the boundary crosses a real port. Owner, 2026-12-08: none of the
Pmod connectors is populated, so a pad loopback needs no wiring.

## Question

When a registered path crosses a real pad (fabric -> output buffer -> pad -> input buffer -> fabric), (1) does packing the two registers into the pad's input/output logic move the
board's first failure clock, and by how much, (2) does the tool's figure for the loop (routed, slow corner) rank the arms as the board does and how far is it from the board,
and (3) how does the share of the clock period that the pad crossing takes at the failure clock compare with the char flow's quarter-period boundary charge?

## The pin and the circuit

- **Pin:** Pmod JA, pin 1 (master XDC `boards/nexys_a7_100t/Nexys-A7-100T-Master.xdc`: `JA[1]`, `PACKAGE_PIN C17`, bank 15), top-level port `JA1`, LVCMOS33. Nothing else drives it (the connector is not populated;
  no other design logic or constraint touches it), and **no switch is read, SW0 in particular**: the design's only inputs are CLK100MHZ, CPU_RESETN and the UART. The lowest drive (DRIVE 4) and SLOW slew are used first.
  The pad has no load but the board's own trace, so the loopback is the output buffer's signal into the same pad's input buffer, in one `IOBUF` (T tied low, so it always drives).
- **Path:** a 32-bit LFSR (seed `0xC0DE1234`, mask `0x80200003`, as 296) gives one bit per clock; bit 0 goes through the output register to the pad; the input register reads the pad back, a second fabric register
  follows it, and a checker compares that with the bit sent three registers earlier (latency 3). A bit read differently is an error: errors are counted (rise errors: expected 1, read 0; fall errors: expected 0, read 1), the received bits are folded into a CRC signature,
  and the number of ones is counted. 2^20 bits per run. The core is `designs/b304_nexys_realpin/rtl/m6_core.sv` (simulated in Icarus Verilog with the pad as a wire; the reference is in `reference.json`: 0 errors).
- **Library block:** the 296 blocks (`arp_responder`, `igmp_join`) are **not** put on this path. A pad carries one bit per clock, and those blocks have 8-bit AXI-stream and handshake ports of 20 to 40 bits; a serialiser that fits them to one pin would add its own shift-register and
  counter logic to the path under test, which would be the worst path, not the pad's. The pattern path stands in: it is the minimal path with a register at each end of the pad, which is the structure the char flow's quarter-period charge stands for (a port with a register behind it). What this loses is the block's own logic behind the port: the result is about the pad crossing, not about any block.
- **Harness:** brief 296's: the test clock is an MMCM that the host reconfigures over its DRP port, the clock actually produced is counted on the board at every step, the XADC is read at the start and end of every step.

## Arms

| Arm | Registers at the pad | Drive, slew | Why |
|---|---|---|---|
| A | fabric registers at both ends (`IOB FALSE`: not packed) | DRIVE 4, SLOW | the baseline: a registered boundary with the registers placed by the tool wherever it likes |
| B | output and input registers packed into the pad's input/output logic (`IOB TRUE`) | DRIVE 4, SLOW | the same registered boundary with no fabric route between register and buffer |
| C (optional, pre-listed) | as B | DRIVE 12, FAST | does a faster pad change the failure clock the way the tool says |

Three bitstreams, one build per arm per round. **At most 8 builds** in all.

## I/O constraints and the tool figure

The loop is fabric register -> output buffer -> pad -> input buffer -> fabric register, one clock period of the test clock. Vivado cannot time through a pad, so the loop is cut at the port and timed in two halves. Each side is given
half of the build's period as the far side's allowance (set_output_delay -max T/2 on the output side, set_input_delay -max T/2 on the input side, both relative to the test clock; -min 0 for both), which also makes the tool work at both sides; the pad's trace
(a few millimetres on an unpopulated header) is taken as zero. With these delays **loop slack = output slack + input slack** (derivation: the output path has slack T - T/2 - a_out, the input path T - T/2 + c_cap - setup - a_in; their sum is T + c_cap - setup - a_out - a_in, the loop's slack with the launch clock's insertion included in a_out).
The XDC lines are written in the build's own XDC with a comment that names the terms (tCO, trace, buffer, data valid).

- **Tool figure (primary): `Fmax_loop = 1000 / (T - (S_out + S_in))`**, the two slacks being the worst setup slack of the paths to port JA1 and from port JA1 in the routed design, slow corner, T the build's period in ns. The
  design's own routed WNS and `Fmax_design = 1000 / (T - WNS)` are also recorded (they use the worst single side, so `Fmax_design` is the slower of the two sides' own Fmax at half a period each).
- `report_timing` of the pad path (to JA1 and from JA1, full clock expanded, slow corner) is recorded for every build from the routed checkpoint (analysis only, no further run of the design); the data-path delay of each side, split into the part before the output buffer
  (clock-to-output of the register and its route) and the buffer, and, on the input side, the buffer and the part after it plus setup, is read from it.
- Uncertainty: the two sides each carry the clock uncertainty (MMCM jitter and phase error), the real loop carries it once, so `Fmax_loop` is a little pessimistic (by the uncertainty, tenths of a nanosecond at most); this is said where the figure is used.

**Second-build rule.** If an arm's loop slack in its first build is above +0.30 ns or below -1.50 ns, that arm is rebuilt with the target at the grid clock nearest its `Fmax_loop` and the rebuilt build is the result (the first is kept in the records, tool figures only).
First builds: 125 MHz (8 ns; M 10, D 1, O 8) for all three arms. Each arm's rebuild sets its own target; arms A and B are therefore compared at equal effort only when their targets are equal, which is stated in the results (the tool's Fmax of one arm moved by 1 to 5 % with the target in 296).

## The board measure (296's style)

- The grid is 296's, extended downward: every achievable clock from **50** to 464 MHz, each at least 1.5 % above the previous (134 points; `points.py`). The sweep starts at 50 MHz because a slow-slew pad loop is expected to fail well below 296's 100 MHz.
- Per bitstream, **3 loads** (a fresh SRAM load each, `board_check --runs 3`); per load an up-sweep with **5 runs per step**, stopped two steps after the first step at which all 5 runs fail, at 464 MHz, above 85 C or at a hung test, then a down-sweep to the bottom. A step is void if the measured clock is outside 0.5 % of its set value or LOCKED is not seen (repeated once).
- **A failing run:** `done` not seen, or the signature, the word count, the error count (must be 0), or a sub-signature differs from the reference. The **error count of every run** is recorded. `f_first` of a load is the lowest grid clock with at least one failing run, `f_all` the lowest with 5 of 5, `f_clean` the highest clean clock below `f_first`; a bitstream's value is the median of its three loads.
- **Validity check:** the lowest three steps (50 to 52 MHz) must be clean in all runs (a pad with something attached, or a pad that cannot swing, would show there); if not, the sweep is not a valid measurement and is reported as such, not as a failure clock.
- Conditions: XADC die temperature, VCCINT and VCCAUX at the start and end of every step. Stop at a die temperature of 85 C. Board holds are under 30 minutes each, through `_handoff/nexys_board.lock`; a Vivado build is never started while a hold is running, so builds come first.

## Comparisons stated now

Grid steps are at least 1.5 % apart; placement noise is about 3 % sd of the first-failure clock (briefs 299, 301). **A difference under 2 grid steps (about 3 %) is "not separable"**, in the board figures and in the tool figures.

1. **Board, A against B (the registered boundary packed into the pad's logic):** `r_AB = f_first(B) / f_first(A)` (medians of 3 loads). Classes: "gain" if B is at least 2 grid steps above A, "none" (not separable) if within 2 steps, "loss" if at least 2 steps below. C against B the same way.
2. **Tool, A against B:** `Fmax_loop(B) / Fmax_loop(A)`, class by the same 3 % band. The tool's ranking is **seen on the board** if the two classes agree; and a magnitude check: the board ratio within 0.15 of the tool's.
3. **Each arm, board against tool:** `f_first / Fmax_loop`.
4. **Each arm, board against the char flow's quarter-period charge.** The char flow (briefs 274 and 276, `FDA_OOC_IO_DELAY_FRAC` 0.25, reference = the block's own clock insertion) leaves a block three quarters of the period at each port and has no pad buffer in an out-of-context run. Two readings:
   (a) **the char-flow-style figure** `f_char = 1000 / (max(d_out_fab, d_in_fab) / 0.75)`, where `d_out_fab` is the data-path delay of the output side before the output buffer and `d_in_fab` the input side's delay after the input buffer plus setup (the parts a block-alone run sees), from the routed reports; the board's `f_first / f_char` is then how far the char flow's way of costing a port is from the board;
   (b) **the share of the failure period**: `share_out = d_out / T_fail` and `share_in = d_in / T_fail`, `T_fail = 1000 / f_first`, `d_out` and `d_in` the whole data-path delays of the two sides (including the pad buffers), set against the char flow's 0.25 per side.

## Expected results (written before any build)

These are guesses from 294 and 296 (fabric paths first failed at 2.0 to 2.6 times the tool's Fmax at 29 to 31 C) and from the datasheet's I/O timing being derated less between the slow corner and a cool typical die than fabric timing; none is a rule.

- Tool: `Fmax_loop` of A between 70 and 160 MHz; B above A by 5 to 60 %; C above B.
- Board `f_first / Fmax_loop` between 1.0 and 2.0 for each arm (lower than 296's 2.2 to 2.6, because pad delays derate less); the arms' ratios within 0.4 of one another.
- Board, A against B: B above A, a "gain" of 5 to 50 %. The tool agrees with the board's class.
- Char flow: the board's first failure is **below** `f_char` in every arm, by 2 to 6 times, because `f_char` omits the pad buffers; `share_out + share_in` is above 0.5 (the char flow's two quarters) at the failure clock.
- Temperature: die 28 to 40 C throughout; `report_power` under 0.3 W.
- Not expected: a failure at a clock whose routed loop slack is positive by more than the uncertainty (that would be a finding, said plainly).

## Not claimed

Anything about other pins, boards, dice, temperatures, voltages, placements, I/O standards other than LVCMOS33 or a pad with a connector, cable or load attached (a real board's trace and receiver add delay this one does not); the first failure of this pattern on this die is not a safe limit. One placement per
bitstream, one die. The pattern path stands in for a library block, and the result is not a statement about `arp_responder` or any block. The tool's loop figure is built from two port paths with a half-period split; it is not an STA result for a real external device.

## Amendments

Any choice made after seeing a result is added here, dated, with the word "amendment".

### Amendment 1, 2026-12-08 16:45, after the first builds A_a, B_a and C_a (125 MHz) were routed and read, before any second build or board run

Both items are choices or corrections made after seeing a result, so they are labelled here.

1. **Slow-corner figure on both sides (correction).** The first read of the pad paths took the input side from a report at the default corner, which for the input path was not the slow corner. The tool figure above says "slow corner"; it is now made by
   `report_timing -corner Slow` for both the path to JA1 and the path from JA1 (`paths.tcl`), and the fast-corner reports are kept as information only. The three first builds were re-read this way (records/paths). Slow-corner loop slacks at 125 MHz (8 ns): A_a -4.444 ns, B_a +1.335 ns, C_a +2.585 ns;
   `Fmax_loop` 80.4, 150.0 and 184.7 MHz.
2. **Second-build clocks (the rule above applied).** A_a (-4.444 ns) is below -1.50 ns and B_a and C_a are above +0.30 ns, so every arm is rebuilt at the grid clock nearest its `Fmax_loop`: **A_b 80.519 MHz** (M 62, D 7, O 11), **B_b 150.000 MHz** (M 12, D 1, O 8), **C_b 185.714 MHz** (M 52, D 7, O 4).
   The second builds are the results; the first builds stay in the records as tool figures only. Total builds: 6 of the allowed 8. Arms are therefore compared at unequal targets, as stated above.
3. **Rule breach by the first agent (recorded).** After `take_heavy_slot.sh` refused, that agent ran a roughly 3 GB Vivado analysis probe without a heavy slot. All Vivado runs since go through the slot script; the breach is listed in the report's Known gaps.
