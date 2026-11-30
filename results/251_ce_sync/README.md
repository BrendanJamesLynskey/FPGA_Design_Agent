# results/251_ce_sync: does Vivado credit the multicycle settling time of a clock-enabled synchroniser? (brief 251)

Owner's practice (2026-11-29): a 2-FF synchroniser whose flip-flops are clock-enabled every 2 clocks, so each stage gets about two
periods to settle; it trades latency for MTBF. Edwards (2026, section 5.3) recommends AMD's XPM CDC macros and Vivado's
`report_synchronizer_mtbf`. This folder measures the block `ip_lib/ce_sync` against `xpm_cdc_single` with the same tool.

Status: PRE-REGISTRATION (written before the comparison runs below finished; see section 1). Results: section 3 once filled.

## 1. Pre-registration

Written 2026-11-30 00:5x GMT (clock time from `date` in the commit that adds this file), at the commit that adds it. Two things happened before it:
a smoke run of one configuration (`ce_2_2_2.000`, a first version of the block), which found that DONT_TOUCH on the stages makes the
synthesiser build the clock enable as a LUT hold mux (no MTBF report, CDC-17), so the block was changed (ASYNC_REG only) and the smoke run
repeated; and a three-way synthesis-only variant check of that attribute (`raw/variants/`). No XPM run and no comparison had been seen.

Question: does `report_synchronizer_mtbf` credit the multicycle path (M clocks) that the block's own constraints give between its stages?

Design: `rig/mtbf251_top.v`: a source register in clk_a (100 MHz) toggling every 4 clk_a, one synchroniser chain into clk_b, one output
register in clk_b. Part xck26-sfvc784-2LV-c, Vivado 2026.1, out of context, place and route, one run per configuration, clk_b period
2.000 ns (500 MHz). Constraints: the flow's `flow/xpm_cdc.tcl` (XPM rules) and the block's `constraints/ce_sync.tcl`, both applied after synthesis.

Arms (configuration `<kind>_<stages>_<M>_<clk_b ns>`): `ce_2_2` (our block, 2 stages, M = 2), `xpm_2`, `xpm_3`, `xpm_4` (`xpm_cdc_single`,
DEST_SYNC_FF = 2, 3, 4), and one extra, `ce_3_2` (3 stages, M = 2).

Recorded per arm: the MTBF and the total settling time `report_synchronizer_mtbf` prints, the settling slack of each stage
(`report_timing` between ASYNC_REG flip-flops), the exceptions written, `report_cdc` and `cdc_structure` verdicts, LUT and flip-flop counts, and the
latency in destination clocks (the block: measured in simulation at every enable phase; XPM: by structure, N flip-flops in series, N clocks).

Expectation (written before the XPM runs): Vivado builds the settling time from the slack of the timed paths, so with the multicycle path of 2 the CE chain's
first stage-to-stage slack is about two periods less the path delay; I expect the report to credit it, and the CE chain with 2 stages to
show a settling time near the 3-stage XPM chain's and a higher MTBF than the 2-stage XPM chain's. Decision rule: it is credited if the
chain's settling time exceeds the 2-stage XPM chain's by at least one clock period less 0.5 ns; if not, the requirement gate does not use Vivado's figure
for this block and computes MTBF from the settling slack with the stated formula, labelled as ours.
