# p4_fir_dsp_loose: statements not carried at the last stage reached

Customer: the model oracle (simulated). `n/a` = the statement came in the request, so it did not pass the interview or the summary. Evidence is the line the decision rests on (file:line); a statement judged lost shows the best partial line, if any.

| Id | Source | Statement | Interview | Summary | Spec | Build | First change | Named items (spec / build) | Build evidence |
|---|---|---|---|---|---|---|---|---|---|
| R2 | request | Input samples are 16-bit signed. The 32 coefficients are 16-bit signed (Q1.15) and fixed: they are in `data/coeffs.hex`, one per line, tap 0 | n/a | n/a | carried | lost | build | all kept | rtl/fir_dp.sv:2: // y[n] = saturate16((sum_k h[k]*x[n-k] + 0x4000) >>> 15), h[k] = h[31-k] (data/coeffs.hex, tap 0 first |
| R10 | request | 0x018 OUT_POP RO bit 31 = 1 and bits 15:0 = the oldest output, which is removed by the read; bit 31 = 0 and 0 otherwise when the FIFO is emp | n/a | n/a | carried | changed | build | OUT_POP (verbatim / dropped) | rtl/fir_core.sv:37: localparam logic [11:0] A_DONE  = 12'h024; |
| R11 | request | 0x01C STATUS RO bit 0 BUSY, bits 15:4 input FIFO count (0 to 1,024), bits 31:20 output FIFO count | n/a | n/a | carried | changed | build | STATUS (verbatim / paraphrased) | rtl/fir_core.sv:2: // clk domain: JTAG register port, registers, counters, LEDs, FIFO ends, command/status handshakes. |
| R15 | request | There is no UART on this board. | n/a | n/a | carried | lost | build | all kept | rtl/fir32_top.sv:1: // fir32_top: board top. Only instantiates the MMCM, the reset generator, jtag_bus and the register  |
| R20 | request | After `h_re`, `h_rdata` must show the addressed register within 2 clocks and hold it. | n/a | n/a | carried | changed | build | 2 clocks (verbatim / dropped) | rtl/fir32_top.sv:59: logic        h_we, h_re; |
| R23 | request | 0x004 BUILD RO the bitstream's USR_ACCESS word (the USR_ACCESSE2 primitive); I check it against the build record before every test | n/a | n/a | carried | changed | build | USR_ACCESS (verbatim / paraphrased) | rtl/fir_core.sv:30: localparam logic [11:0] A_BUILD = 12'h004; |
| R24 | request | 0x008 SCRATCH RW 32 bits, reads back what was written, resets to 0 | n/a | n/a | carried | changed | build | SCRATCH (verbatim / paraphrased) | rtl/fir_core.sv:53: logic [31:0] scratch; |
| R25 | request | The board is the Kria KR260 (K26). | n/a | n/a | carried | changed | build | all kept | design.xdc:2: ## (kr260-pins.xdc). Pins and I/O standards are the board's; do not edit pin numbers. |
| A1 | answer | The run processes only as many samples as the output FIFO has room for, and the rest stay in the input FIFO. | carried | lost | carried | lost | summary | all kept | rtl/fir_dp.sv:10: // counters, resets the output FIFO and answers with an ack message. A run of n samples answers with a |

## Not elicited (in the hidden spec, never given to the agent)

- Reset: both FIFOs empty, the filter history zero, SAT_COUNT 0, SAMPLES_DONE 0, STATUS 0, CTRL 0.
- RUN while BUSY is ignored. RUN with an empty input FIFO does nothing and BUSY stays 0. CLEAR while BUSY stops the run at once and clears everything; CLEAR wins over RUN written in the same clock.
- The output FIFO has 1,024 words. If a run would produce more outputs than there is room in the output FIFO, the run processes only as many samples as there is room for and leaves the rest in the input
- IN_PUSH with a full input FIFO is ignored; the sample is lost and not counted. IN_PUSH while BUSY is accepted if there is room and is processed in the same run if it arrives before the FIFO has been d
- OUT_POP of an empty FIFO returns 0 (bit 31 clear) and removes nothing.
- The 16-bit input is two's-complement. The sum is exact in a 40-bit accumulator; rounding adds 0x4000 before the shift. Saturation clips to -32768 and +32767 and increments SAT_COUNT once per saturated
- The first output of a run corresponds to the first input of that run (no latency visible to the host: outputs appear in the output FIFO in input order, one per input). The history carries over between
- STATUS counts are the number of samples now in each FIFO. SAMPLES_DONE is 32 bits and wraps.
- The datapath clock is 250 MHz derived from the 25 MHz board clock; the FIFOs cross between the bus clock and the datapath clock with asynchronous FIFOs; STATUS and counters are read in the bus clock d
- Names and files: the top-level module is named `p4_fir_dsp_top` in `rtl/p4_fir_dsp_top.sv`; the register-port core (the logic behind the `h_*` port, with no vendor primitive) is a separate module name
