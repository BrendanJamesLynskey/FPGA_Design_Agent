# Design specification: r1_sync_fifo

Owner: Designer
Status: generated, not approved
Version: 045778514f76

Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. A change to a record or to a prose block makes a new version, and an approval applies to one version only.

## Summary

<!-- filled:summary -->
- `r1_sync_fifo`: Synchronous first-word-fall-through FIFO with almost-full flag.
- 10 interface items, 3 parameters, 1 clock, 1 register, 3 architecture blocks, 1 RTL file.
- 5 measured results; 28 gaps and 2 open questions recorded.
<!-- /filled:summary -->

## Overview

<!-- prose:overview -->
This design is a synchronous FIFO with an almost-full flag, targeting the xc7a100tcsg324-1 part on the Nexys A7-100T board. It runs in a single clock domain with one active-high synchronous reset. It has no board pin for the clock and is simulated standalone. The top module, sync_fifo, is a first-word-fall-through queue: the oldest entry is always present on rd_data, and rd_en pops it. A write request stores wr_data. The FIFO reports full, empty, a registered almost_full flag, and a count of the entries it holds. The design is split into three blocks. The mem block is the storage, a small distributed-RAM (LUTRAM) array with a synchronous write and an asynchronous read at the read pointer. The ptr_count block keeps the write pointer, the read pointer and the occupancy counter. The top level connects them and produces the flags. The RTL is a single file. The data width, depth and almost-full threshold are parameters, and the parameter table gives their default values. The count output is the only register-like item, and it is a read-only output port. The block has no register bus. The records show no measurements, open questions or gaps. The resource figures are predictions, not measured results: the architecture predicts no block RAM and no DSP slices, and only a small number of LUTs and flip-flops for the default parameters.
<!-- /prose:overview -->

## Identity and target

<!-- filled:identity -->
| Item | Value |
|---|---|
| design | r1_sync_fifo |
| part | xc7a100tcsg324-1 |
| board | nexys_a7_100t |
| top module | sync_fifo |
| tool | Vivado 2026.1 |
<!-- /filled:identity -->

## Interface

<!-- filled:interface -->
| Name | Direction | Width | Description |
|---|---|---|---|
| clk |  | 1 | clock input of the block |
| rst |  | 1 | input, synchronous reset active high |
| wr_en |  | 1 | input, write request |
| wr_data |  | WIDTH | input, data to write |
| rd_en |  | 1 | input, read request (pop) |
| rd_data |  | WIDTH | output, head entry (first-word-fall-through) |
| full |  | 1 | output, count == DEPTH |
| empty |  | 1 | output, count == 0 |
| almost_full |  | 1 | output, registered, count >= AF_LEVEL |
| count |  | $clog2(DEPTH)+1 | output, number of entries held |
<!-- /filled:interface -->

## Parameters

<!-- filled:parameters -->
| Name | Value | Range | Meaning |
|---|---|---|---|
| WIDTH | 8 | 1 or more | Data width in bits. The spec gives no timing rate for it; the block is constrained at 100 MHz. The record does not show that the spec's value was simulated. |
| DEPTH | 8 | power of two, at least 4 (spec assumption) | Number of entries. The pointer width is $clog2(DEPTH); the RTL does not check the power-of-two rule. The record does not show that the spec's value was simulated. |
| AF_LEVEL | 6 | 1 to DEPTH (spec assumption) | almost_full is high when count is at least this value. The record does not show that the spec's value was simulated. |
<!-- /filled:parameters -->

## Clocks and resets

<!-- filled:clocks -->
| Clock | MHz | Note |
|---|---|---|
| clk | 100.0 | runs/20261201-222351-cc5a/r1_sync_fifo/design.xdc |

| Reset | Active | Note |
|---|---|---|
| rst | high | Synchronous (rtl/sync_fifo.sv). It clears wr_ptr, rd_ptr, cnt and almost_full; the memory is not cleared. The same registers also have initial values of 0 from configuration. |
<!-- /filled:clocks -->

## Register map

<!-- filled:registers -->
| Offset | Name | Access | Reset | Fields |
|---|---|---|---|---|
| none | count | ro | 0 | [$clog2(DEPTH):0] output port, not a bus register; the block has no register bus |
<!-- /filled:registers -->

## Architecture

<!-- filled:architecture -->
| Block | Function |
|---|---|
| sync_fifo | Top. Single-clock FWFT FIFO, registered almost_full, count/full/empty flags. |
| mem | DEPTH x WIDTH distributed-RAM (LUTRAM) storage with asynchronous read at rd_ptr, synchronous write. |
| ptr_count | Write pointer, read pointer and occupancy counter with synchronous reset. |
<!-- /filled:architecture -->

## Budgets and measured results

<!-- filled:budgets -->
Budget in the specification:

| Resource | Budget |
|---|---|
| luts | under 100 for defaults |
| ffs | under 100 for defaults |
| bram | 0 |
| dsp | 0 |

Predicted by the architecture:

| Resource | Predicted |
|---|---|
| lut | [15, 60] |
| ff | [15, 40] |
| bram_tile | 0 |
| dsp | 0 |

Measured results:

| ID | What | Value | Unit | Record | SHA-256 | Conditions |
|---|---|---|---|---|---|---|
| M1 | simulation seeds run | 3 |  | runs/20261201-222351-cc5a/r1_sync_fifo/build/verif/verif_gates.json | 372f851c2d7e15e6 | Verilator coverage simulation of the RTL against the Modeller's model, every seed the bench ran |
| M2 | line coverage | not measured | % | runs/20261201-222351-cc5a/r1_sync_fifo/build/verif/verif_gates.json | 372f851c2d7e15e6 | Verilator coverage simulation of the RTL against the Modeller's model, every seed the bench ran |
| M3 | toggle coverage | not measured | % | runs/20261201-222351-cc5a/r1_sync_fifo/build/verif/verif_gates.json | 372f851c2d7e15e6 | Verilator coverage simulation of the RTL against the Modeller's model, every seed the bench ran |
| M4 | functional coverage bins hit | 0.0 (0/0) |  | runs/20261201-222351-cc5a/r1_sync_fifo/build/verif/verif_gates.json | 372f851c2d7e15e6 | Verilator coverage simulation of the RTL against the Modeller's model, every seed the bench ran |
| M5 | cover properties hit | 0.0 | % | runs/20261201-222351-cc5a/r1_sync_fifo/build/verif/verif_gates.json | 372f851c2d7e15e6 | Verilator coverage simulation of the RTL against the Modeller's model, every seed the bench ran |
<!-- /filled:budgets -->

## Design decisions and their reasons

<!-- prose:decisions -->
The design uses a single clock with a synchronous, active-high reset. This keeps the FIFO free of clock-domain crossings, and the pointers and counter come back to a known state on the clock edge. The records give no further reason for choosing synchronous over asynchronous reset. Storage is distributed RAM rather than block RAM. The records state the choice and the zero block RAM budget, and the small default depth and width fit that. The asynchronous read at the read pointer is what gives first-word-fall-through behaviour, because the head entry is visible on rd_data without a read cycle. Writes are synchronous. The records do not explain why first-word-fall-through was preferred over a registered read, so that reason is not stated here. The almost_full output is registered, and the interface note defines it as the count reaching the AF_LEVEL parameter. Registering it gives a flag that comes directly from a flip-flop, but the records do not give the timing reason, and they do not say how many cycles of lag this adds relative to count. The full and empty flags are described as comparisons of count with DEPTH and with zero. The count output is one bit wider than the pointer index, as the interface width $clog2(DEPTH)+1 shows, so it can represent the full depth as well as zero. The pointer and counter logic sits in its own block, apart from the storage, so each can be read separately. The records give no behaviour for a write when full or a read when empty, so this specification does not describe it. No gaps or open questions are recorded against these choices.
<!-- /prose:decisions -->

## Open items

<!-- filled:open -->
- Gap (REQ-16): REQ-16 has no passing evidence for every proof method: analysis (post_route:setup) is not run (the stage that makes this evidence did not run): gate post_route:setup = None
- Gap (E1): review evidence is partial: the specification and the architecture were approved automatically, with no human review (review off; the interview oracle openai/gpt-6-luna only answered the interview questions); the interview asked 4 questions, 0 answered and 4 defaulted
- Gap (E2): simulation evidence is partial: verification reached V2 of V3 (the run asked for V2); the checks that did not pass or did not run are listed in the evidence row
- Gap (E3): build evidence is fail: Vivado base build; flow stages that ran: rtl, post_synth
- Gap (constraints): stage constraints was not run: the run stopped before this stage (done)
- Gap (synthesis): stage synthesis was not run: the run stopped before this stage (done)
- Gap (implementation): stage implementation was not run: the run stopped before this stage (done)
- Gap (timing-closure): stage timing-closure was not run: the run stopped before this stage (done)
- Gap (power-closure): stage power-closure was not run: the run stopped before this stage (done)
- Gap (drc-closure): stage drc-closure was not run: the run stopped before this stage (done)
- Gap (configuration-and-debug): stage configuration-and-debug was not run: the run stopped before this stage (done)
- Gap (formal): formal checks were planned for REQ-01, REQ-22, REQ-02, REQ-23, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-17, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-18, REQ-19, REQ-20, REQ-15, REQ-21 and did not run; each was replaced by a simulation check (verif/testplan.yaml replan). Reason recorded: SymbiYosys is not installed so random simulation against the model replaces the proof.
- Gap (resources): resources not measured: no current Vivado build of this design has been recorded
- Gap (timing): timing not measured: no current Vivado build of this design has been recorded
- Gap (power): power not measured: no current Vivado build of this design has been recorded
- Gap (latency): latency not measured: the run measured no latency; the spec's latency promise is checked only by the benches
- Gap (throughput): throughput not measured: the run measured no throughput
- Gap (coverage): The functional bins and cover properties both read 0.0 percent with 0 of 0 counted, so no bin or property was counted in the record; line, toggle and mutation figures were not measured. The functional bins and the cover properties therefore agree with each other only because both are empty. Compare the cover results with the functional coverage before adding stimulus.
- Gap (reset_values): rtl/sync_fifo.sv resets wr_ptr, rd_ptr, cnt and almost_full to 0, so after rst count is 0, empty high, full low, almost_full low. The spec lists rst as a synchronous active-high port, while the assumptions record a "reprogram" default with no reset input; the RTL has the rst port and also initial values of 0, so both hold. The spec disagrees with itself here.
- Gap (rd_data_empty): rd_data is mem[rd_ptr] with no gating, so while empty is high it shows stale or unwritten memory. The memory has no initial value and is not reset, so the value is not defined and is not checked.
- Gap (priority_full_empty): In rtl/sync_fifo.sv full and empty mask the requests: a write at full is ignored even with rd_en high (count becomes DEPTH-1 because the read is accepted), and a read at empty is ignored even with wr_en high (count becomes 1). Acceptance uses the flags before the edge, so a same-cycle read does not make room for a write at full.
- Gap (latency_count): Counted from the RTL: count, full, empty and almost_full change at the edge that accepts the write (1 clock), since almost_full uses cnt_next. rd_data is a combinational read of the memory at rd_ptr, so a written word is visible on rd_data from the edge that makes empty low, with no extra register. This matches the spec; it was not measured.
- Gap (parameter_limits): The RTL does not check DEPTH or AF_LEVEL against the spec ranges. A DEPTH that is not a power of two breaks the pointer wrap, because the pointers are $clog2(DEPTH) bits and wrap at a power of two.
- Gap (simulated_parameters): The record does not say which parameter values the benches ran; only the defaults of WIDTH 8, DEPTH 8 and AF_LEVEL 6 are documented and no other values are claimed as tested. The spec's values were not shown to be simulated.
- Gap (clock_period): design.xdc creates clk with a 10.00 ns period and a 5 ns high time, matching the spec's 100 MHz. It sets 2.0 ns max and 0.0 ns min input and output delays on all other ports.
- Gap (memory_style): ARCHITECTURE.md predicts LUTRAM; the RTL has an unsynchronised combinational read of a plain array, and the mapping was not seen in a build.
- Gap (spec_port_direction): spec.yaml lists every port with direction internal and role none, while rtl/sync_fifo.sv declares real input and output ports. The RTL is what was built; the spec's wording only means that no port is bound to a board pin.
- Gap (reset_assumption): The interview defaulted the reset question to the reprogram model with no reset input; nobody answered. The RTL and spec.yaml keep an rst input, so the default was not followed for the port list.
- Open question: Should DEPTH and AF_LEVEL be checked in the RTL or by an elaboration assertion, given the spec's legal ranges?
- Open question: Is the reset model rst input (spec.yaml) or reprogram-only (the interview default)? The RTL supports both.
- Next step: Compare the cover results with the functional coverage before adding any stimulus; both read 0 of 0, so check why no bin or property was counted in verif_gates.json, then re-run the Verilator coverage command to reach V3.
- Next step: Find why the Vivado base build failed after post_synth (build/base/gates.json) and fix it, then re-run flow/run_vivado.sh for the base build.
- Next step: Run constraints through to timing closure so REQ-16 (timing at 10 ns) gets post_route setup evidence, and record resources, timing and power.
- Next step: Install SymbiYosys if the formal checks are wanted, or accept the simulation replacements in verif/testplan.yaml.
- Next step: Have a person review spec.yaml and ARCHITECTURE.md, which were approved automatically.
<!-- /filled:open -->

## RTL files

<!-- filled:rtl -->
| File | SHA-256 |
|---|---|
| rtl/sync_fifo.sv | c6686497c63bb450 |
<!-- /filled:rtl -->

## Records

<!-- filled:records -->
| File | SHA-256 | What it is |
|---|---|---|
| architecture.yaml | 49b2abe3ff975f5c | the architecture |
| spec.yaml | 78cbe9371553a622 | the specification |
| handover.yaml | b5195323f95450a5 | the handover |
<!-- /filled:records -->
