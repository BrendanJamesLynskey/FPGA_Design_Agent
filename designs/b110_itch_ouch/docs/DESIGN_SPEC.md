# Design specification: b110_itch_ouch

Owner: Designer
Status: generated, not approved
Version: e809e01479f9

Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. A change to a record or to a prose block makes a new version, and an approval applies to one version only.

## Summary

<!-- filled:summary -->
- `b110_itch_ouch`: ITCH 5.0 over MoldUDP64 in, OUCH 5.0 out, phase 1 (simulation).
- 6 interface items, 6 parameters, 1 clock, 0 registers, 6 architecture blocks, 9 RTL files.
- 15 measured results; 11 gaps and 2 open questions recorded.
<!-- /filled:summary -->

## Overview

<!-- prose:overview -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:overview -->

## Identity and target

<!-- filled:identity -->
| Item | Value |
|---|---|
| design | b110_itch_ouch |
| part | xck26-sfvc784-2LV-c |
| board | Kria KR260 (K26 SOM) |
| top module | itch_ouch_top (wrapped with input registers in ooc_wrap for the out-of-context build) |
| tool | Vivado 2026.1 |
<!-- /filled:identity -->

## Interface

<!-- filled:interface -->
| Name | Direction | Width | Description |
|---|---|---|---|
| payload input |  |  | s_v, s_d[63:0], s_sof, s_eof, s_keep[7:0], s_err (UDP payload words): byte 0 in bits 7:0; keep is low-contiguous on the last word; the messages of a packet are delivered before its frame check is known |
| order frame output |  |  | o_v, o_d[63:0], o_sof, o_eof, o_keep[7:0], o_abort (stub port): eight words, never paused; o_abort cancels the frame in flight (speculative start only) |
| configuration and clears |  |  | cfg_* static inputs and one-clock clr_* pulses: configuration is static while traffic runs; clr_book starts a table sweep during which events are dropped and counted |
| B feed (brief 191) |  |  | sb_v, sb_d[63:0], sb_sof, sb_eof, sb_keep[7:0], sb_err (the second UDP payload stream): used only with DUAL_FEED 1 (tie to 0 otherwise); first copy of each packet wins, the other feed fills a gap if its header is in before the first feed's next packet; adds 4 clocks |
| reject bits (brief 191) |  |  | vd_v, vd_pass, vd_rej[7:0], rej_seen[7:0], cnt_ab (feed arbiter counters): vd_v is one clock after the verdict, the same number of clocks for every outcome; vd_rej has one bit per check and shows all that failed |
| observation |  |  | flags, cnt (45 counters of 32 bits), tu_* top-of-book update record, tob_* registers: counters wrap, never saturate; every counter is defined in the datasheet |
<!-- /filled:interface -->

## Parameters

<!-- filled:parameters -->
| Name | Value | Range | Meaning |
|---|---|---|---|
| N_INST | 4 | 2 to 8 | instruments watched, found through Stock Directory messages |
| LEVELS | 8 | 4 or 8 | price levels per side and instrument; more distinct prices makes the instrument inexact |
| ORD_AW | 8 | 4 to 16 (tested at 5, 6, 8 and 10) | order table index bits, so 2^ORD_AW live orders; two live orders with one index make the instrument inexact |
| PARSE_INPLACE | 0 | 0 or 1 | brief 191, 1 decodes a message where it lies (eight copies of the decoder with the start byte fixed) instead of shifting it to byte 0 first; same output |
| DUAL_FEED | 0 | 0 or 1 | brief 191, 1 puts the A/B feed arbiter in front of mold_rx and uses the sb_* inputs; adds 4 clocks |
| ARB_AW | 5 | 4 to 10 | brief 191, feed arbiter FIFO depth per feed, 2^ARB_AW words |
<!-- /filled:parameters -->

## Clocks and resets

<!-- filled:clocks -->
| Clock | MHz | Note |
|---|---|---|
| clk | 161.132 | the 10G core user clock (nominally 161.1328125 MHz); the out-of-context build constrains the period 6.2061 ns, the 4-decimal rounding of the nominal |

| Reset | Active | Note |
|---|---|---|
| rst | high | synchronous; resets every register including the counters and starts the table sweep; one clock domain, no asynchronous input |
<!-- /filled:clocks -->

## Register map

<!-- filled:registers -->
The design has no register map in its specification.
<!-- /filled:registers -->

## Architecture

<!-- filled:architecture -->
| Block | Function |
|---|---|
| mold_rx | MoldUDP64 1.00 receiver on 64-bit UDP payload words: header, session lock, sequence checks (gap, duplicate, overlap), message blocks of any alignment, delivered raw one clock after their last byte |
| itch_dec | Nasdaq TotalView-ITCH 5.0 decoder: aligns a message and gives one registered event for A, F, E, C, X, D, U, S and R; other types are skipped by length; malformed messages counted |
| book_core | stock-locate map from Stock Directory messages, order table (direct mapped on the reference), per-instrument per-side price ladders, best-level tree, top-of-book registers and update record; two-entry event queue; speculative-start candidate flag |
| risk_glue | decision rule of trade64 on the book's candidate, pre-trade risk (arm, kill switch, gap, stale, size, position, price band), order numbers, positions, four-entry order queue, speculative commit or abort |
| ouch_enter | OUCH 5.0 Enter Order (56 bytes) in a SoupBinTCP 3.00 Unsequenced Data packet (59 bytes) as eight 64-bit words, started speculatively and abortable |
| itch_ouch_top | wiring, flags and the 45-counter bus |
<!-- /filled:architecture -->

## Budgets and measured results

<!-- filled:budgets -->
Predicted by the architecture:

| Resource | Predicted |
|---|---|
| lut | [3000, 12000] |
| ff | [3000, 12000] |
| bram_tile | 0 |
| dsp | 0 |

Measured results:

| ID | What | Value | Unit | Record | SHA-256 | Conditions |
|---|---|---|---|---|---|---|
| M1 | clocks from the last byte of a message to its top-of-book update (Add Order) | 7 | clocks | results/b110/latency_sim.json | c181bd7465d88060 | simulation, one clock |
| M2 | clocks from the last byte of the triggering message to the first word of the order frame, frame started at the risk verdict | 8 | clocks | results/b110/latency_sim.json | c181bd7465d88060 | simulation, one clock |
| M3 | the same with the frame started speculatively, before the verdict | 3 | clocks | results/b110/latency_sim.json | c181bd7465d88060 | simulation, one clock; only when the frame is idle and no earlier candidate is in flight |
| M4 | the order frame's first word after the decision (the verdict, or the candidate when speculative) is known | 1 | clocks | results/b110/latency_sim.json | c181bd7465d88060 | simulation, one clock; the same figure the 96 design has from its decision register to its order logic |
| M5 | clocks per message with payloads back to back and no idle clock, mixed Add, Delete and Replace; nothing dropped | 3.838 | clocks | results/b110/throughput_sim.json | a4e3cf74c3714041 | simulation; one 64-bit word a clock is accepted, so the figure is the input's own rate for these message sizes |
| M6 | LUTs of itch_ouch_top at the required clock (including the LUTs used as memory) | 6621 | LUT | results/b110/ooc/itch_ouch_top.json | 4d84f7e2e85d9bc5 | out of context, Vivado 2026.1, one thread, default parameters; the wrapper's input registers are not counted |
| M7 | registers of itch_ouch_top at the required clock | 5223 | FF | results/b110/ooc/itch_ouch_top.json | 4d84f7e2e85d9bc5 | as M6 |
| M8 | worst setup slack at the required clock | 0.109 | ns | results/b110/ooc/itch_ouch_top.json | 4d84f7e2e85d9bc5 | out of context, post-route, period 6.2061 ns, no clock buffer or jitter |
| M9 | worst hold slack at the required clock | 0.055 | ns | results/b110/ooc/itch_ouch_top.json | 4d84f7e2e85d9bc5 | as M8 |
| M10 | fastest clock period tried that closed | 5.0 | ns | results/b110/ooc/itch_ouch_top.json | 4d84f7e2e85d9bc5 | a closed point out of the three tried, not a bound; as M8 |
| M11 | seeded faults killed by the bench | 58 | faults | results/b110/mutation.json | 2c13eb56b06109db | simulation, the whole bench per fault |
| M12 | seeded faults that build and were tried | 58 | faults | results/b110/mutation.json | 2c13eb56b06109db | as M11 |
| M13 | of those LUTs, the ones used as distributed memory (the order table and the price ladders) | 1728 | LUT | results/b110/ooc/itch_ouch_top.json | 4d84f7e2e85d9bc5 | as M6 |
| M14 | block RAM tiles used | 0 | tiles | results/b110/ooc/itch_ouch_top.json | 4d84f7e2e85d9bc5 | as M6 |
| M15 | the 96 design's bench-feed path, simulated, from the price word in the MAC register to the order's preamble in the MAC register (default build with the clock crossing) | 7 | clocks | results/b96c/core_sim_default.json | 21559dbac7b4decb | simulation of the whole 96 core; a different quantity from M2 and M3 (see the datasheet's comparison) |
<!-- /filled:budgets -->

## Design decisions and their reasons

<!-- prose:decisions -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:decisions -->

## Open items

<!-- filled:open -->
- Gap (board_run): Not run on a board; phase 2 would bring it behind the 10G MAC of the KR260 design (docs/phase2_integration.md).
- Gap (power): Not measured; an out-of-context build has no realistic activity and nothing ran on a board.
- Gap (E6): Out of context the clock has no buffer or jitter and the inputs are registered in the wrapper; inside the 10G core the clock and placement can differ. Only the default parameters were built.
- Gap (throughput): Measured in simulation only, and the figure is the rate of the input stream for these message sizes, not a limit of the path; no figure on a board.
- Gap (tcp): No TCP, SoupBinTCP login, client heartbeat or response handling; the frame goes to a stub port. docs/tcp_plan.md compares the options and recommends one for phase 2; it was not built or timed.
- Gap (ethernet): The path starts at the UDP payload. Header handling, the frame check and the late frame verdict of the 10G MAC are phase 2 (docs/phase2_integration.md); until then a bad frame cannot recall messages already applied or an order already triggered.
- Gap (spec): Field layouts were read from the public Nasdaq documents; the items that were recalled or assumed are marked UNCONFIRMED in docs/spec_notes.md, among them whether older OUCH 5.0 ports expect a 4 byte price and whether a TagValue length counts its tag byte. No order was ever accepted by anything but our own model.
- Gap (book): Not a full-depth book. Behaviour a user could guess wrong - more distinct prices than LEVELS or two live orders with one table index make the instrument inexact and orders on it are refused until clr_book; the position counts the quantity sent, not filled; a Replace never triggers an order; the candidate's verdict uses the book after the triggering message.
- Gap (simulators): Simulated with Icarus Verilog and cocotb only; no Verilator simulation and no formal proof of the protocol layer.
- Gap (cdc): One clock domain and no asynchronous input, so no clock-domain-crossing check applies; the crossing into the 10G core's clock is phase 2.
- Gap (data): Synthetic data from one generator with its own message mix; the figures say how the block behaves on that mix, nothing about a market.
- Open question: Is the speculative start worth its abort path once the TCP headers and the 10G chain are in front of the frame?
- Open question: Should a Replace trigger an order, given that its side is known one clock after an Add's?
- Next step: Write the phase 2 brief from docs/phase2_integration.md - the adapter from the MAC's words, the late frame verdict, registers, and in-context timing on the KR260.
- Next step: Build the TCP fast path of docs/tcp_plan.md option A and test it against a software exchange on the host PC.
- Next step: Decide with the board latency whether the book-dependent risk verdict should be replaced by a faster partial check.
<!-- /filled:open -->

## RTL files

<!-- filled:rtl -->
| File | SHA-256 |
|---|---|
| rtl/book_core.sv | 11d4625e34c1694b |
| rtl/feed_arb.sv | e523ff419e52e683 |
| rtl/feed_arb_in.sv | 77db45af279cd13e |
| rtl/itch_dec.sv | 816b19c5cc47df03 |
| rtl/itch_ouch_top.sv | 8f5d552941866af7 |
| rtl/itch_pkg.sv | b93c375a93ee6324 |
| rtl/mold_rx.sv | 2439cc5a50ff2655 |
| rtl/ouch_enter.sv | 95066c0f3caaf67b |
| rtl/risk_glue.sv | 9d3d031147f19db0 |
<!-- /filled:rtl -->

## Records

<!-- filled:records -->
| File | SHA-256 | What it is |
|---|---|---|
| architecture.yaml | f7c4ab8e6e41ee77 | the architecture |
| handover.yaml | 8146d7d22b4560a6 | the handover |
<!-- /filled:records -->
