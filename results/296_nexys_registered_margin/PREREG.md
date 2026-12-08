# Pre-registration, brief 296: does registering a block's boundary move its failure clock on the board, as the tool says it should?

Written 2026-12-07 23:37 (stamped with `date`), before any build and before any board run. Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1),
Vivado 2026.1, the owner's one board, JTAG SRAM loads only. Brief 286 added registered-boundary variants (`reg_in`) to IP-library blocks on the tool's
estimate that they raise Fmax; brief 294 showed how to find a real failure clock (a run-time clock sweep over the DRP port). This test applies 294's method
to two base/registered pairs of 286.

## Question

For each pair, is the lowest clock at which the registered variant first gives a wrong result higher than the base variant's, and by about the ratio
of the tool's Fmax of the two builds? If the tool's ranking is right, the board's first-failure ratio (registered / base) has the same sign and size as the
tool's Fmax ratio (registered / base).

## Pairs (chosen before any build, by a rule)

Source: `results/286_registered_boundary/records/rows.json`, rows of part xc7a100tcsg324-1. Rule: of the Artix-7 pairs whose **registered** char Fmax is at most
200 MHz (a block whose Fmax is higher is expected to outrun the 464 MHz clock buffer before it fails: brief 293's adc_histogram did not fail at 2.49 times its
tool figure, brief 294's carry chain failed at 2.03 times), take the pair with the largest tool gain and the pair with the smallest absolute tool gain.

| Pair | Block and point | Variant pair | Char Fmax base / registered (MHz) | Tool gain in the char flow | Why |
|---|---|---|---|---|---|
| A | `arp_responder`, CACHE_N 4, HOLDOFF 8 | `base` / `reg_in` | 126.0 / 156.0 | +23.8 % | the largest gain under the rule; this one should move |
| B | `igmp_join`, N_GROUPS 4, TICK_CLKS 64, UNSOL_TICKS 4 | `base` / `reg_in` | 128.3 / 128.3 | +0.0 % | the smallest absolute gain under the rule; this one should not move |

Rows excluded by the rule, for the record: `crc32_step` word_reg (+28.0 %, 282.9 MHz registered), `fir` dsp_bram_reg/dist_ram_reg (registered 256 to 268 MHz),
`mdio_master` (264 to 274 MHz), `dds_awg` lut_reg LUT_W 8 (216 MHz). HOLDOFF, TICK_CLKS and UNSOL_TICKS are set small so that the block's timers and replies act
during a run (the char rows used the entries' defaults; these parameters do not change the width of the paths named in the char rows' worst-path notes, a claim
the builds' timing reports are used to check, see Not claimed).

Four bitstreams: `arp_base`, `arp_reg`, `igmp_base`, `igmp_reg`. One part per bitstream, one placement per build.

## Circuits and stimulus

The 294 harness (`designs/b294_nexys_margin`), copied as `designs/b296_nexys_regpair`: test clock from an MMCM reconfigured over its DRP port by the host through the UART
(D 1..10, M, O; VCO 600 to 1200 MHz), the clock actually produced counted on the board by a 1 ms gate at every step, XADC read at the start and end of every step, a 32-bit
LFSR (seed `0xC0DE1234`, mask `0x80200003`) driving the block, a signature (a CRC fold) of every clock's observed outputs and the word count. 2^20 clocks per run
(1,048,576). The harness's adder and adc_histogram circuits are removed. **No SW0 or any switch is read**; the only inputs are CLK100MHZ, CPU_RESETN and the UART.

The wrapper drives the block's ports from combinational logic of the generator's state registers (no output register between the generator and the block), as an upstream block with
output logic would; this is what the char flow's boundary budget (a quarter of the period) stands for, and it is the only place where a registered boundary can matter on the board.
The logic depth of the generator's cones is read from the tool's worst path of each build and reported.

- `arp` (BLOCK 3): the receive stream is a repeating frame of 42 bytes, then 6 idle clocks. Per frame the LFSR chooses: an ARP request (7 of 8) or reply (1 of 8); the sender protocol address from a pool of
  8 addresses (10.0.1.p), the sender hardware address from the pool index and the frame count, the target protocol address own_ip (3 of 4) or another address; tuser with tlast on 1 frame in 32.
  A lookup is offered every clock with an address from the same pool or one outside it (1 in 4); flush on about 1 clock in 4096; `m_axis_tready` follows an LFSR bit (high 3 of 4 clocks).
  The cache has 4 entries and the pool 8 addresses, so entries are learnt, updated and replaced in turn.
- `igmp` (BLOCK 4): a repeating frame of 42 bytes (constants from `rtl/m6_igmp_frames.svh`, made by `gen_igmp_frames.py` with correct IP and IGMP checksums): a general query, a group-specific
  query for one of the 4 groups, or another host's report for one of them (LFSR picks), then 6 idle clocks; `group_en` is a 4-bit register that changes (one bit toggles) on about 1 clock in 2048;
  `m_axis_tready` as above. TICK_CLKS 64 so timers run out and reports and leaves are sent during a run.
- Every clock the wrapper folds the block's outputs into the signature (the transmit stream bytes and flags, the lookup result or the events, as each block has) and into three
  sub-signatures (receive-path outputs, transmit stream, lookup and events), which are read back as the "failing group" record in place of failing bits (a sum of a CRC fold cannot name a bit).
  After the stimulus ends the wrapper waits 128 clocks (the block's tail) before it signals the end.
- Reference signatures and sub-signatures are from simulation (Icarus Verilog) of the same RTL, seed and length, for each of the four variants (the variants differ in latency, so each has its own);
  an independent Python model is not used (the stimulus and the block are both the RTL under test; the simulation checks the block against its own bench in the library), so the signature shows
  repeatability between the simulation and the board, not correctness of the block.

If a block's worst path cannot be made to toggle every cycle by the stimulus, a pass proves less (brief 294's caveat): for `arp` the lookup comparison toggles every clock but the frame-end
verdict path (the target and sender comparisons) acts once per 48 clocks; for `igmp` the group comparison acts once per frame end and the timers on each tick (every 64 clocks). Whether the
build's worst path is one of these is read from its timing report and stated in the README.

## The clock and the sweep (as brief 294)

The grid is `results/294_nexys_timing_margin/points.py` (91 clocks from 100 to 464 MHz, at least 1.5 % apart, the same (M, D, O) choices), copied. Per bitstream, three loads (a fresh SRAM load each, `board_check --runs 3`);
per load an up-sweep from 100 MHz with **5 runs per step**, stopped two steps after the first step at which all 5 runs fail, at 464 MHz, above 85 C, or at a hung test, then a down-sweep back to 100 MHz.
Limits (DS181 at -1): VCO 600 to 1200 MHz, BUFG 464 MHz; a circuit that does not fail by 464 MHz reports "no failure up to 464 MHz", a lower bound.

**Void step**: measured clock outside 0.5 % of 100 MHz * M / (D * O), or LOCKED not seen: repeated once, then void. **Failing run** (294's rule): `done` not seen within 3 times the expected duration plus 1 s,
or the signature, the word count or any of the three sub-signatures differs from the reference. `f_first` of a sweep is the lowest grid clock with at least one failing run, `f_all` the lowest with 5 of 5 failing, `f_clean` the highest
grid clock below `f_first`; a bitstream's value is the median of its 3 up-sweeps.

## Build targets and the second-build rule

All four are built with a 200 MHz test clock (M 10, D 1, O 5), default flow, one routing. `Fmax_tool = 1000 / (T - WNS)` of the test clock in the post-route timing summary (the slow corner, as the char flow). **Second-build rule**:
if the routed WNS of a build is above +0.30 ns or below -1.50 ns, that pair is rebuilt (both variants) with the target at the grid clock nearest the geometric mean of the two builds' estimates, as separate labelled bitstreams, and the
rebuilt pair is the result (the first pair of builds is kept in the records). Both variants of a pair always share a target, so the tool ratio compares like with like. Its worst path's endpoints are recorded.

## Measures

| Measure | Source |
|---|---|
| Tool Fmax, base and registered | the formula above, per build |
| Tool ratio | `Fmax_tool(reg) / Fmax_tool(base)`, also the char flow's ratio from 286 for reference (1.238 for A, 1.000 for B) |
| Board `f_first`, `f_all`, `f_clean` | as above, per bitstream, with die temperature and VCCINT at those steps |
| Board ratio | `f_first(reg) / f_first(base)` (and the same for `f_all`), with the three loads' spread; if one variant has no failure, a lower bound (464 / f_first of the other, or none) |
| Failing group | which sub-signatures differ at the first failing step |
| Conditions | XADC die temperature, VCCINT, VCCAUX at every step; `report_power` of each build |

**Classes**: a ratio r is "gain" if r >= 1.03, "none" if 0.97 < r < 1.03, "loss" if r <= 0.97 (3 % is the placement spread of brief 283's control; the board grid is 1.5 % wide). **The tool's ranking is seen on the board for a pair** if the
board ratio and the tool ratio (this harness's builds) fall in the same class. A magnitude check on top: the board ratio is within 0.10 of the tool ratio.
**The tool's ranking is not seen on the board** if (a) for pair A the board ratio is below 1.03 while the tool's is 1.03 or more, or the reverse; (b) for pair B the board ratio is 1.03 or more (or 0.97 or less) while the tool's is
within the none class; or (c) the bitstream of a pair does not fail by 464 MHz for both variants, in which case the pair is "not decided" (reported plainly, not as agreement).

## Expected result (written before any build)

Basis: brief 294 (carry chain failed at 2.03 times its tool Fmax in the same harness, the same die at 29 C), brief 293 (adc_histogram passed 2.2 to 2.5 times its figure), and brief 286 (the char flow gives pair A
+23.8 % because of the boundary budget; the harness's generator logic is the board's stand-in for it, so the effect on the board is expected to be smaller or equal).

- Tool ratio in this harness: pair A between 1.00 and 1.30 (the generator's cones act as the boundary); pair B between 0.95 and 1.05 (its worst path is inside the block).
- Board first failure over tool Fmax of the same build: between 1.8 and 2.6 for each build (294's two values); the absolute clocks follow once the builds' Fmax are known and are added as a dated amendment before the first board run.
- Board ratio: pair A: gain (1.05 to 1.35), pair B: none (0.97 to 1.03 is not required of a 1.5 %-wide grid; it is expected within +-5 %). If either bitstream of a pair is not seen to fail by 464 MHz, that pair is "not decided".
- Temperature: die 28 to 40 C throughout; no step is expected to approach 85 C (outputs of a small block; report_power under 0.5 W).
- Not expected: a failure at a clock whose routed slack is positive (that would be a finding).

## Board and conditions

JTAG SRAM loads only, through `flow/program.py` inside `flow/board_check.py`, never flash. Wall power; each build's `report_power` passes the 2.0 W and 85 C gate. One hold at a time through
`_handoff/nexys_board.lock` (noclobber), each under 30 minutes, released between bitstreams (brief 295 shares the board). A step whose die temperature passes 85 C is stopped and recorded. The board's last SRAM load stays loaded; what
it ran last is recorded in the README.

## Analysis of (oooooo), no new runs

From brief 293's records, `ip_lib/adc_histogram/char/xc7a100tcsg324-1.json` and the build reports: the path that fails to close at the quoted clock inside brief 293's harness (4 to 5.5 % below the quote), what the char flow's boundary budget
(a quarter period, `FDA_OOC_IO_DELAY_FRAC` 0.25, `FDA_OOC_IO_REF` insertion) assumed for that path, and what the harness gives it; one paragraph for the char-flow ticket (cccccc) on what a per-entry boundary budget would change.

## Not claimed

Anything about other dice, temperatures, voltages or placements; the first failure of this stimulus on this die is not a safe limit. The char rows of 286 used the entries' defaults for HOLDOFF, TICK_CLKS and UNSOL_TICKS and other
parameter points than these builds' where the entry has them; the timing reports of the builds say whether the same paths limit. A bench or signature agreement does not show the block correct (the library's own benches do).

## Amendments

Any choice made after seeing a result is added here, dated, with the word "amendment".

**Amendment 1, 2026-12-08 00:14, after the four first builds and before any board run (build facts and the absolute ranges they allow; no rule is changed).**
Routed WNS of the test clock at the 5 ns (200 MHz) target, slow corner, `Fmax_tool = 1000 / (5 - WNS)`:

| Build | WNS (ns) | Fmax_tool (MHz) | Worst path (source -> destination, levels) |
|---|---|---|---|
| `arp_base_a` | -0.197 | 192.4 | `u_blk/c_ip_reg[2][11]` -> `u_blk/ho_t_reg[10]/R`, 7 (3 CARRY4): cache entry, compare with the lookup address, to the holdoff counter's reset: inside the block |
| `arp_reg_a` | -0.430 | 184.2 | `u_blk/g_regin.q_ip_reg[2]` -> `u_blk/ho_t_reg[1]/R`, 6 (3 CARRY4): the same path, from the registered lookup address |
| `igmp_base_a` | -2.628 | 131.1 | `u_blk/q_mrt_r_reg[0]` -> `u_blk/rq_reg[1][7]/D`, 10 (4 CARRY4): the random-delay multiplier, inside the block |
| `igmp_reg_a` | -2.280 | 137.4 | `u_blk/q_mrt_r_reg[1]` -> `u_blk/rq_reg[0][7]/D`, 9 (4 CARRY4): the same path |

1. **The tool's ratio in this harness for pair A is 0.957 (class "loss"), not the 1.00 to 1.30 expected above.** In both A builds the worst path starts at a register inside the block (the cache or the registered lookup address) and none starts at a
   harness port; the +23.8 % of the char flow came from a path that began at a port with a quarter-period input delay, and in this harness that path is no longer the worst. The expected range for the tool ratio of pair A is therefore recorded as missed.
   The classification rule is unchanged: the pair is judged by whether the board's ratio falls in the same class as the tool's ratio of these builds (here "loss", r <= 0.97, with the 3 % band the rule fixes).
2. **Second-build rule for pair B.** Both B builds have routed WNS below -1.50 ns, so pair B is rebuilt with the target at the grid clock nearest the geometric mean of the two estimates (134.19 MHz): 134.286 MHz (M 47, D 5, O 7), builds `igmp_base_b` and
   `igmp_reg_b`. The first pair (`_a`) is kept in the records (tool figures only) and is not swept; the rebuilt pair is the result for B. Pair A is inside the window (-1.50 to +0.30 ns) and is not rebuilt.
3. **Absolute ranges** from the registered expectation of 1.8 to 2.6 times `Fmax_tool` for the first failing clock: `arp_base_a` 346 to 500 MHz, `arp_reg_a` 332 to 479 MHz; the grid ends at 457.143 MHz, so a failure of `arp_base_a` may not be seen (then "no failure up to
   457.143 MHz"). The B ranges follow the rebuilt pair's WNS and are added as amendment 2 before B's first board run.
4. The harness's logic depth: the worst paths of the first builds show that the generator's combinational cones are not the limit in any build (their paths begin inside the block). The boundary stand-in therefore did not become the block's worst path; this is
   a result about this harness and these two blocks, not about boundaries in general.

**Amendment 2, 2026-12-08 00:37, after the rebuilt `igmp_base_b` and before any board run of pair B (build facts; no rule changed). Board results of pair A (both variants, 3 loads each) were already in when this was written;
they are reported in the README and did not influence any choice here.**
`igmp_base_b` (target 134.286 MHz, 7.447 ns): routed WNS -0.225 ns, `Fmax_tool` = 1000 / (7.447 + 0.225) = 130.3 MHz. Its worst path starts at the generator (`fsel_reg[3]`, through the frame ROM) and ends in the block's
IP-checksum accumulator (`u_blk/ig_acc_reg[29]`), 16 levels (11 CARRY4): a path from the harness into the block, unlike every first build's worst path. Expected first failure of this build at 1.8 to 2.6 times 130.3 = 235 to 339 MHz.
`igmp_reg_b` is built after the board hold of `igmp_base_b` (the build flow refuses a Vivado run while the board's Vivado session programs the part; it is run in a slot of its own); its figures are added as amendment 3.
Everything pre-registered applies to the rebuilt pair; the first pair's (`_a`) tool figures stay in the records.

**Amendment 3, 2026-12-08 00:44, after the rebuilt `igmp_reg_b` and before its board run (build facts; no rule changed).** `igmp_reg_b` (target 134.286 MHz): routed WNS +0.079 ns, `Fmax_tool` = 1000 / (7.447 - 0.079) = 135.7 MHz; worst path the block's
random-delay multiplier (`q_mrt_r_reg[1]` -> `rq_reg[3][6]`, 10 levels, 4 CARRY4), inside the block. The tool ratio of pair B (rebuilt) is 135.7 / 130.3 = 1.041 (class "gain" by the rule's 3 % band, although inside the 0.95 to 1.05 range written for it); the base build's worst path is the
generator-to-block checksum path (amendment 2), which the registered variant removes, so the tool sees a gain here and none for pair A: the reverse of what the char flow's rows (A +23.8 %, B +0.0 %) suggested. Expected first failure of this build, 1.8 to 2.6 times
135.7 = 244 to 353 MHz. The board sweep of `igmp_base_b` was under way when this was written (its first load had a first failure at 335.714 MHz); no choice here depends on it.
