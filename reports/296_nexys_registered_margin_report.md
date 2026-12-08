# Brief 296 report: does registering a block's boundary move its failure clock on the Nexys A7, as the tool says it should?

Plain headline: **the registered variant of `arp_responder` failed at the same clock as its base on the board (428.571 MHz, in all six loads, ratio 1.000), while the tool's Fmax for the two builds had it 4.3 % lower (ratio 0.957) and the library's characterisation had it 23.8 % higher; the registered variant of `igmp_join` failed 4.3 % higher than its base (350.0 against 335.714 MHz, in all six loads), as the tool's ratio for the two builds (1.041) said, where the library's characterisation had no change. The board followed the tool's ranking in one pair of two, and agreed with neither boundary-budget figure of the library, because in this harness the boundary path was the worst path in only one of the four builds. In all four bitstreams the first failure was 2.23 to 2.58 times the tool's Fmax, on one die at 31 C.** The model that did the work is Claude Sonnet 5.5; no model produced a score.

## Done

- Pre-registration first ([PREREG.md](../results/296_nexys_registered_margin/PREREG.md), committed before any build): two pairs chosen by a rule (the largest and the smallest tool gain among the Artix-7 pairs of brief 286 whose registered Fmax is at most 200 MHz), the stimulus, the grid, the failure rule, the classes ("gain" at 1.03 or more, "loss" at 0.97 or less), the second-build rule, the expected ranges. Three amendments (build facts, the second-build rule for `igmp_join`), each said so.
- A harness ([designs/b296_nexys_regpair](../designs/b296_nexys_regpair/README.md)) copied from brief 294's: MMCM test clock reconfigured at run time over its DRP port, XADC readings at every step, two new circuits (`arp_responder` and `igmp_join` driven by a frame generator through combinational logic, each in `base` and `reg_in`), a signature and three sub-signatures (groups of outputs), the block reset at the start of every run. No switch is read.
- Reference signatures from Icarus Verilog at full length ([reference.json](../results/296_nexys_registered_margin/reference.json)).
- Six builds (Vivado 2026.1; the second-build rule rebuilt the `igmp_join` pair at 134.286 MHz) and twelve board loads in four holds of about 11 minutes each, `arp_base_a`, `arp_reg_a`, `igmp_base_b`, `igmp_reg_b`, 3 loads each; 75 to 89 up steps per load, 5 runs per step.
- An analysis of the worst setup endpoints of the four swept builds from their routed checkpoints, and the analysis the brief asked for on why `adc_histogram`'s quoted clock did not close inside brief 293's harness (from records, no new run), with a paragraph for the char-flow ticket.
- Records, README, this report, the design's handover documents, a sentence in `docs/ip_variants.md`, the README row, the journal line, the site entry.

## How it was verified

- Simulation: `python3 -m pytest -q designs/b296_nexys_regpair/tests` (DRP registers against the AMD function for every grid point and for illegal requests; two starts of each of the four variants give the same signature; the stimulus reaches the block, with frames sent, events and lookup hits counted; a seeded fault on the transmit byte changes the signature and only the transmit group; the IGMP frames' checksums are right and the generated ROM is current; the host sweep against a model of the registers, with a threshold, a hang and a void step).
- Builds: `results/296_nexys_registered_margin/build_all.sh` (one heavy slot, Vivado 2026.1, memory cap 4G, measured peak 2.3 GiB). `collect.py` reads the routed WNS of the test clock from the post-route timing summary.
- Board: `board_hold.sh <build> 3`, each hold under 30 minutes under `_handoff/nexys_board.lock`, released between holds; JTAG SRAM only; the program step checks the device, the build ID and the power and junction gates. Die temperature 30.2 to 31.0 C and VCCINT 1.005 to 1.007 V at every step.
- Before each push: `flow/tests/test_105a_constraint_gates.py`, `flow/tests/test_144_verified.py` and `flow/lint.sh`; `python flow/doccheck.py --check --strict`, `pytest site/tests` and the site build for the last commit (in the PR description).

## What the numbers say (and do not)

- Pair A (`arp_responder`): tool ratio 0.957 (class "loss"), board ratio 1.000 (class "none"): by the pre-registered rule, the tool's ranking was not seen on the board (the classes differ), although the board's ratio is 0.043 from the tool's, inside the 0.10 magnitude check and inside the single-run spread of 5 to 6 %. Pair B (`igmp_join`, rebuilt pair): tool 1.041, board 1.043, both "gain": seen.
- Why the library's figures did not appear: the char flow charges a quarter period on every port and registering the port removes that. In these builds the worst path of both `arp_responder` variants is inside the block (cache entry, address compare, holdoff timer), so registering the port gains nothing and its path is slightly longer by placement; in `igmp_base_b` the worst path is from the generator's frame ROM into the checksum accumulators, a boundary path that `reg_in` removes, which gives the tool and the board their 4 % gain.
- The expectation written first was missed for the tool's ratio of A (0.957 against 1.00 to 1.30) and the board ratio of A (1.000 against 1.05 to 1.35), met for the tool's ratio of B and for the board ratio of B within 5 %, and met for the board over tool ratio of every build (2.23 to 2.58 against 1.8 to 2.6).
- Failing groups: transmit stream first in both `arp_responder` builds, transmit stream and events in both `igmp_join` builds. The sub-signature names the group, not the path; the tool's worst endpoints are ones that could change those outputs.
- The failure is sharp: in 11 of 12 loads the first failing step is the all-fail step; no run hung at a first failing step; the down-sweep's highest clean clock equals the up-sweep's last clean clock in all loads.
- `adc_histogram`'s closure gap in brief 293's harness (4 to 7 % below the quote) is placement and routing of one run (the data path's route delay moved from 2.59 to 4.11 ns between builds) plus 0.08 to 0.175 ns of MMCM clock uncertainty and skew that an out-of-context run with its clock on a port does not show in the same way; the char flow's boundary budget did not touch this row (181.7 against 181.4 MHz), its worst path being register to register.

## What is illustrative

- The particular stimulus (frame mix, pool sizes, flush and group-toggle rates), HOLDOFF 8, TICK_CLKS 64, UNSOL_TICKS 4, the 2^20 clocks per run, the 1.5 % grid, and the 200 MHz first target.
- Pair B's 4 %: the difference between two builds' worst paths, one through the harness and one inside the block; at the 200 MHz target the same pair differed by 4.8 % with the block's multiplier the worst path in both.

## Known gaps

- See [the results README](../results/296_nexys_registered_margin/README.md#known-gaps-and-limits): two pairs only; one die, one temperature; one routing per bitstream; the stimulus does not make every worst path toggle every clock; the boundary stand-in is logic in the same die and not a real port; the first pair of builds for B was not swept; conditions read at step start and end only.

## Gotchas

- The build flow refuses a Vivado run while the board's Vivado hardware-manager session is programming the part (limit of one Vivado job on the PC): a build started inside a board hold is refused or refuses the next load's program step. `board_hold.sh` sets `FDA_VIVADO_MAX=2`, so a build that is already running is not disturbed, and `igmp_reg_b` was built once between holds (the first attempt, started a moment before a hold, was refused).
- A stateful block must be reset at the start of every run: without it the second start of the test gave a different signature in simulation (cache, timers and hold-off counters persisted). The wrapper holds the block in reset for 8 clocks after every start.
- A variable part select of a constant in an `always_comb` case made Icarus Verilog warn that constant selects in always_* blocks are not supported; the byte table was moved to a function.
- `get_timing_paths` has no `-unique_endpoints`; `-nworst 1` already gives one path per endpoint.
- The six generated build directories (`designs/b296_pt_*`) must be out of `designs/` when `test_144_verified.py`, `flow/lint.sh` and `doccheck` run (they scan every folder); they were moved aside after the last board hold.

## Follow-ups for the planner

- Test a registered variant behind a real board pin or a real MAC, so that the boundary is a port and the char flow's quarter-period charge can be compared with a measurement; the harness cannot do this.
- Decide whether the char flow should state a per-entry boundary budget (the paragraph in the results README); this brief did not change the flow.
- Record the measured Vivado peak (2.3 GiB for this design) in the peak table (`resources/vivado_peak.py` has no sample for it).
- A repeat of one pair with three placements per variant (different seeds) would say how much of the 4 % of pair B is placement.

## Course impact

- None. No lesson of the FPGA course states the effect of registering a block's boundary on the board.

## How to explain this in an interview

- The tool said registering the ports of one block would raise its Fmax by a quarter and of another not at all; on a real chip the first did not gain and the second gained 4 %, because what matters is whether the registered path was the worst one, which depends on what drives the block.
- A board test gives a failing clock that is about 2.2 to 2.6 times the tool's slow-corner figure on this die at room temperature, and it follows the tool's differences between two builds of one block when those differences come from different worst paths, not when they come from placement noise.
