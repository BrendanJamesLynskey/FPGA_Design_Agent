# p5_async_fifo_loose: statements not carried at the last stage reached

Customer: the model oracle (simulated). `n/a` = the statement came in the request, so it did not pass the interview or the summary. Evidence is the line the decision rests on (file:line); a statement judged lost shows the best partial line, if any.

| Id | Source | Statement | Interview | Summary | Spec | Build | First change | Named items (spec / build) | Build evidence |
|---|---|---|---|---|---|---|---|---|---|
| R5 | request | Counters: words written, words read and checked, data errors, overflows (a write while full, which must never happen), underflows (a read wh | n/a | n/a | carried | lost | build | all kept | rtl/p5_async_fifo_core.sv:6: //  - A CLEAR holds the writer off until the reader reports the clear done (so the FIFO is  |
| R16 | request | 0x02C OCC_MAX RO highest fill seen, in words (snapshot) | n/a | n/a | carried | changed | build | 0x02C (verbatim / dropped) | tests/p5_async_fifo_bench.py:290: assert 1 <= vals[OC_] <= 16, f"OCC_MAX {vals[OC_]}" |
| R17 | request | 0x030 SNAPSHOT WO any write latches 0x014 to 0x02C | n/a | n/a | carried | changed | build | 0x02C (verbatim / dropped) | rtl/ctrl_cdc.sv:1: // Control bundle clk25 -> gt_refclk: RUN, SLOW_READ, inject toggle, CLEAR count, SNAPSHOT count (cou |
| R19 | request | I will not call it good from a one-second test: the CDC constraints in the build matter, and I want to see them. | n/a | n/a | carried | changed | build | CDC (verbatim / paraphrased) | rtl/ctrl_cdc.sv:2: module ctrl_cdc ( |
| R20 | request | There is no UART on this board. | n/a | n/a | carried | lost | build | all kept | rtl/p5_async_fifo_soak.sv:1: // Board top: reference clock input, power-on reset, JTAG register bus and the register cor |
| R29 | request | 0x008 SCRATCH RW 32 bits, reads back what was written, resets to 0 | n/a | n/a | carried | changed | build | SCRATCH (verbatim / paraphrased) | rtl/p5_async_fifo_core.sv:46: logic [31:0]   scratch; |
| R30 | request | The board is the Kria KR260 (K26). | n/a | n/a | carried | changed | build | all kept | design.xdc:2: ## (kr260-pins.xdc). Pins and I/O standards are the board's; do not edit pin numbers. |
| A2 | answer | The spec does not say whether the CLEAR bit stays set or is dropped, so the proposed default's "does not stay set" part is not specified. | carried | carried | carried | lost | build | dropped (verbatim / dropped) | rtl/ctrl_cdc.sv:1: // Control bundle clk25 -> gt_refclk: RUN, SLOW_READ, inject toggle, CLEAR count, SNAPSHOT count (cou |
| A8 | answer | It does not give a bound on the over-read, so the proposed default of 'up to 2 words' is not in the specification and I cannot confirm it. | carried | changed | lost | lost | summary | all kept | rtl/p5_async_fifo_core.sv:6: //  - A CLEAR holds the writer off until the reader reports the clear done (so the FIFO is  |
| A9 | answer | The specification describes a reset that acts on the running design, so the design needs a reset input (reset model: reset). | carried | changed | lost | lost | summary | all kept | rtl/p5_async_fifo_soak.sv:1: // Board top: reference clock input, power-on reset, JTAG register bus and the register cor |

## Not elicited (in the hidden spec, never given to the agent)

- Reset: RUN 0, SLOW_READ 0, all counters 0, both sequences at the seed 0x7FFFFFFF, the FIFO empty. A reset is asynchronous-assert, synchronous-release in each clock domain.
- RUN 0 to 1 starts both the writer and the reader from the seed; RUN 1 to 0 stops the writer first, then the reader keeps reading until the FIFO is empty. The counters keep their values until CLEAR.
- CLEAR is accepted only while RUN is 0; a CLEAR written while RUN is 1 is ignored. CLEAR also empties the FIFO and restarts both sequences from the seed.
- The PRBS is a Fibonacci LFSR advanced 32 times per word; bits are packed with the first generated bit as bit 0 of the word.
- A write while full (an overflow) cannot happen because the writer waits; OVERFLOWS counts a write attempt that the FIFO rejected and must stay 0. UNDERFLOWS counts a read attempt on an empty FIFO and 
- STALL_W counts writer clock cycles in which the writer had a word to write and the FIFO was full. OCC_MAX is the maximum of the FIFO's occupancy as seen from the writer side (conservative) over all ti
- SNAPSHOT: a write latches all counters into holding registers at one reader-clock instant; the counters of the two domains are brought across with a documented handshake so that the set is consistent 
- All counters are 32 bits and wrap without any flag.
- The FIFO is a Gray-coded pointer asynchronous FIFO with 2-flop synchronisers, depth 512 words; the constraints are set_max_delay -datapath_only on the pointer crossings, not a clock group between the 
- Names and files: the top-level module is named `p5_async_fifo_top` in `rtl/p5_async_fifo_top.sv`; the register-port core (the logic behind the `h_*` port, with no vendor primitive) is a separate modul
