# Pre-registration, brief 294: where does logic fail on the Nexys A7, and how far is that from the tool's timing?

Written 2026-12-07 (stamped with `date` in the commit), before any build and before any board run. Part `xc7a100tcsg324-1`
(Nexys A7-100T, speed grade -1), Vivado 2026.1, the owner's one board, JTAG SRAM loads only. Brief 293 ran four library rows at
twelve clocks and nothing failed, including two controls at 300 and 400 MHz with routed slack of -2.3 and -3.2 ns, so that test
reached no limit. This test is built to reach one: a path that is exercised every cycle, with the clock swept up in small steps
until results go wrong.

## Question

At which test clock does each circuit first give a wrong result on this board, at which clock does it fail every time, and how
far above the tool's own Fmax (slow corner, routed) are those clocks?

## Circuits (two, one bitstream each, plus a labelled second build if the rule below fires)

| Id | Circuit | What is exercised | Cycles per run | Result checked |
|---|---|---|---|---|
| `add128` | a 128-bit adder, one cycle from operand registers to sum register (a chain of 32 CARRY4) | a full carry ripple (all ones plus one, and its collapse) on about 28 % of the cycles, random operands on 25 %, the rest holds | 2^22 | the signature of the sums (a CRC fold of every sum, compared with simulation), and on chip a per-bit comparison of every sum with a slower 3-stage adder built from 16-bit segments (error count and a 128-bit mask of every bit that was ever wrong) |
| `adcd` | the library's `adc_histogram`, dist_ram variant, driven as in brief 293 (same harness, same stimulus, same reference signature `fd2cfb8b`, 68 words) | whatever the stimulus makes the block do | 2^21 | the signature and the word count |

`add128` operand rule: each cycle a pseudo-random 3-bit value `t` from the 32-bit LFSR of brief 293 (seed `0xC0DE1234`, mask
`0x80200003`) picks one of: `t` in 0..2: a = all ones, b = 1 (sum 0, full ripple up); `t` in 3..5: a = all ones, b = 0 (sum all ones, the
ripple collapses); `t` 6, 7: a = the last four LFSR words as 128 bits, b = the same 128 bits with the two 64-bit halves swapped. A full
ripple therefore happens on a transition between the first two kinds: 2 * (3/8) * (3/8) = 28 % of the cycles, plus random-operand
transitions. The 128-bit window of LFSR words is cleared at each start. Operand registers, the adder's sum register and the
comparison's own pipeline are separate registers (`DONT_TOUCH`), so the fast adder is the only path of its length.

## The clock

One bitstream per circuit; the test clock is set at run time through the MMCM's dynamic reconfiguration port (XAPP888 sequence:
hold RST, read-modify-write the CLKOUT0, CLKFBOUT, DIVCLK, lock and filter registers, release RST, wait for LOCKED), commanded over the
UART. The 100 MHz board clock is the MMCM input and the DRP clock. Settings: DIVCLK_DIVIDE D 1..10, CLKFBOUT_MULT M 2..64 (integer),
CLKOUT0_DIVIDE O 2..63 (integer), with VCO = 100 MHz * M / D in 600..1200 MHz and the output = VCO / O. The lock and filter register
values for each M come from the Clocking Wizard's own table for the 7-series MMCM (Vivado 2026.1 `clk_wiz_v6_0`), read once into
`rtl/m4_mmcm_tab.svh`; the divide-count fields are computed in the RTL and checked against the same file's function in simulation.

Limits (the part's clocking limits at -1, from the knowledge pack's summaries of DS181): VCO 600 to 1200 MHz, MMCM output 4.69 to 800 MHz,
phase-frequency-detector input 10 to 450 MHz, **BUFG 464 MHz**. No step goes above 464 MHz, so a circuit that never fails below the clock
buffer's limit reports "no failure up to 464 MHz", which is a lower bound on its margin and not a failure frequency.

The sweep grid is every achievable frequency 100 MHz * M / (D * O) from 100 to 464 MHz, thinned from the lowest up so that each kept
frequency is at least 1.5 % above the previous one (91 frequencies, largest gap 1.8 %); where one frequency has several (M, D, O) the choice is the
smallest D, then the highest VCO. The grid and the (M, D, O) of each point are in `points.py`, committed with this file.

## Sweep, dwell, runs

Per bitstream load: **an up-sweep** over the grid from 100 MHz, then **a down-sweep** back to 100 MHz from the step after the first all-fail
step (or from the top), and the whole of it **3 times**, each time from a fresh SRAM load (board_check `--runs 3`). One **run** at a step is
one start of the test (go raised, done awaited, go lowered); **5 runs per step**. Dwell: a run lasts its cycle count (about 13 ms to 40 ms at
100 to 300 MHz for `add128`), the step about 0.2 to 0.5 s. At each step: reconfigure, wait for LOCKED, measure the clock with the 1 ms
gate (brief 293's edge counter), read the XADC (die temperature, VCCINT, VCCAUX) before and after the runs. The up-sweep stops 2 steps after
its first all-fail step, at 464 MHz, at a die temperature above 85 C, or at a hung test.

**Void step**: the measured clock is outside 0.5 % of 100 MHz * M / (D * O), or LOCKED is not seen: the step is repeated once, then marked void
(never counted as a pass or a fail).
**Failing run**: `done` not seen within 3 times the expected duration plus 1 s (a hang; the next reconfiguration resets the test core), or signature
different from the reference, or word count different, or (`add128`) error count not 0 or error mask not 0.
**First failure** `f_first` of a sweep: the lowest grid frequency at which at least one of the 5 runs fails; **all-fail** `f_all`: the lowest at which
5 of 5 fail; `f_clean` is the highest grid frequency below `f_first` (all 5 passed). A bitstream's `f_first` is the median of its 3 up-sweeps'
values (and the three are reported).

## Measures

| Measure | Source |
|---|---|
| Tool Fmax at the slow corner, routed | `Fmax_tool = 1000 / (T - WNS)` of the test clock in the post-route timing summary of the programmed bitstream, T the build's target period; the worst path's endpoints are recorded to check it is the adder (add128) |
| Board failure frequency | `f_first`, `f_all`, `f_clean` as above, with the die temperature and VCCINT at those steps |
| Ratio | `f_first / Fmax_tool` and the margin in % `(f_first / Fmax_tool - 1) * 100`; same for `f_all` |
| What failed | `add128`: the set of bits in the error mask at each failing step (the bit numbers, and the count of error cycles); `adcd`: the signature and word count against the reference |
| Conditions | XADC die temperature and VCCINT at every step, and `report_power` of the build |

Build targets: `add128` is built with a 250 MHz test clock (M 10, D 1, O 4), `adcd` with 200 MHz (M 10, D 1, O 5), default flow, one routing. **Second
build rule**: if the routed WNS of a build is above +0.30 ns (the estimate is more than 1.1 times the target clock) or below -1.50 ns (the target was far too fast), one more build is
made with the target at the grid frequency nearest the estimate; it is a separate, labelled bitstream, swept the same way, and both are reported; `Fmax_tool` and the
ratios are given for each bitstream with its own build. The Fmax estimate depends on the target (brief 293 saw a spread of 5 to 6 %), so the ratio carries that uncertainty.

## Expected range (written before any build)

Basis: the tool times at its slow process corner, VCCINT 0.95 V and a junction at the 85 C limit; the board die is at about 31 to 33 C with VCCINT 1.005 V. Brief 293's
`adcd` passed at 400 MHz, 2.2 times its quoted figure and 3.2 ns beyond its slack, which says the ratio for at least that path is 2.2 or more.
A carry chain is a plain delay path (no rare sensitisation, no clock enables), so its failing clock should sit closer to the tool figure than a random-logic path.

- `add128`: `f_first / Fmax_tool` between **1.3 and 2.0**; the absolute range follows once the build's Fmax is known and is added as a dated amendment before the first board run.
- `adcd`: **no failure up to 464 MHz** (the worst path of this block is exercised rarely, and brief 293 saw none to 400 MHz); if one occurs, `f_first / Fmax_tool` of 2.4 or more.
- Temperature: die 30 to 40 C throughout; nothing is expected to approach 85 C (a 128-bit adder at 464 MHz is well under 1 W).
- Not expected: a failure at a clock whose routed slack is positive. That would be a finding.

## Board and conditions

JTAG SRAM loads only, through `flow/program.py` inside `flow/board_check.py`, never flash. Wall power; the build's `report_power` must pass the 2.0 W and 85 C
gate (checked as always). One hold at a time through `_handoff/nexys_board.lock`, each under 30 minutes, released between bitstreams. A step whose die
temperature passes 85 C is stopped and recorded. The board is left unconfigured by this work (its last SRAM load stays loaded); what it ran last is recorded in the README.
The harness is the 293 harness with the clock made reconfigurable, the XADC readable through registers, and the adder added; the `adc_histogram` wrapper is brief 293's file.

## Not claimed

Anything about other dice, temperatures, voltages or placements. One die, one board, one routing per bitstream. A failure clock here is the first
failing step of this stimulus on this die; it is an upper bound on the clock that is safe for any input and says nothing about margin for production.

## Amendments

Any choice made after seeing a result is added here, dated, with the word "amendment".

**Amendment 1, 2026-12-07 13:15, after both builds and before any board run (a statement of the absolute range the build facts allow, not a change of rule).**
Routed WNS of the test clock: `add128` -1.381 ns at its 250 MHz target (4 ns), so `Fmax_tool` = 1000 / (4 + 1.381) = 185.8 MHz, worst path the adder
(`a_f_reg` to `sum_f_reg[125]`, 33 logic levels: 32 CARRY4 and a LUT2); `adcd` -0.904 ns at 200 MHz (5 ns), so `Fmax_tool` = 169.4 MHz (the block's bin RAM write path).
Both are inside the second-build window (-1.50 to +0.30 ns), so no second build was made. Absolute expected ranges from the ratios above:
`add128` first failure between 1.3 * 185.8 = 241.6 and 2.0 * 185.8 = 371.6 MHz; `adcd` no failure up to 464 MHz (a failure would be at 2.4 * 169.4 = 406.6 MHz or higher).
Reference signatures (Icarus Verilog, full length, `reference.json`): `add128` `2ada9548` (4194304 words, equal to the Python model), `adcd` `fd2cfb8b` (68 words, equal to brief 293's).
The build flow's `setup` gate fails for both builds because the build clock is above the tool's Fmax; every other gate passes.

**Amendment 2, 2026-12-07 13:20, after the first board run of `add128_a` (run 1 of 3; runs 2 and 3 were refused by the flow as stale because I fixed the RTL).** The first board run of `add128_a`
found its first failure at 381.25 MHz with error counts above zero but an empty error mask: the result array crossing in `m4_regs` was 208 bits wide for 232 bits of data, so the
top 24 bits of the 128-bit mask never reached the host. Fixed (width 232) and both circuits rebuilt as builds `add128_b` and `adcd_b` (same generics and clocks, so the same build-clock targets); the
second-build rule does not apply to them (it is a bug fix, not a retarget). Everything pre-registered above applies to the `b` builds, and their sweeps are the results. The `a` build's
single run (up-sweep and down-sweep, its signature, error counts and timing) is kept in `records/first_bitstream/` and reported as a replication of the first-failure clock, not counted as one of the three loads.
The ratio prediction above (1.3 to 2.0) was made before this run; the first failure is at 2.05 times the tool Fmax of that build (just above the range).

**Amendment 3, 2026-12-07 16:24, after the board results, for CI.** The repository's CI requires `SIM_ASSERT_CHK(1)` on every XPM clock-domain-crossing instance. The attribute was added to the instances in `m4_regs.sv` after the four builds and all board runs. It is a simulation-only checking attribute and does not change the synthesised netlist, but the bitstreams of the registered results were built from the source without it (so the build stamp of the programmed bitstreams differs from today's source). No result was re-run. The same change set (CI lint) rewrote the carry lookahead of the comparison adder in `m4_wrap_add.sv` from an `always_comb` loop to a generate of the same logic, and added lint stand-ins for the vendor primitives; the simulation tests against the Python model were re-run and pass, the board results were not.
