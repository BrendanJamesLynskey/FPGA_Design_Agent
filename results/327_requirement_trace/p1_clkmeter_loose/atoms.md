# p1_clkmeter_loose: statements not carried at the last stage reached

Customer: the model oracle (simulated). `n/a` = the statement came in the request, so it did not pass the interview or the summary. Evidence is the line the decision rests on (file:line); a statement judged lost shows the best partial line, if any.

| Id | Source | Statement | Interview | Summary | Spec | Build | First change | Named items (spec / build) | Build evidence |
|---|---|---|---|---|---|---|---|---|---|
| R6 | request | When it is done I read how many C3 edges were counted, and how many reference cycles the gate actually lasted (it must equal the gate length | n/a | n/a | carried | lost | build | all kept | rtl/freq_meter_core.sv:44: logic [31:0] scratch, gate_len, count, actual, meas_done, edges, gcnt; |
| R7 | request | LED 0 blinks at about 1 Hz from the C3 clock, LED 1 at about 1 Hz from the reference clock, so I can see both clocks are alive. A control bi | n/a | n/a | carried | lost | build | 1 Hz (verbatim / dropped) | verif/checkers/freq_meter_checker.sv:21: // LED_EN resets to 0, so both LEDs are off just after reset |
| R8 | request | they are off after reset until I turn them on. | n/a | n/a | carried | changed | build | all kept | tests/clkmeter_bench.py:194: for _ in range(400):                      # both LEDs 0 after reset until LED_EN written 1 |
| R17 | request | I expect 25 MHz within 100 ppm (the two oscillators are both only crystals). | n/a | n/a | carried | changed | build | 100 ppm (verbatim / dropped) | design.xdc:10: # LEDs and sfp_tx_disable are static human-visible/slow outputs: no timing relation, so output delay of 0 |
| R19 | request | The reading is for the board file, so it matters. | n/a | n/a | carried | lost | build | all kept | rtl/freq_meter_core.sv:4: //    synchronised edges (no clk_c3-domain logic), so it needs no second crossing. |
| R20 | request | There is no UART on this board. | n/a | n/a | carried | lost | build | all kept | rtl/freq_meter_top.sv:1: // Board top: GT reference clock buffer, startup reset, jtag_bus and the register core. |
| R30 | request | The board is the Kria KR260 (K26). | n/a | n/a | carried | changed | build | all kept | design.xdc:2: ## (kr260-pins.xdc). Pins and I/O standards are the board's; do not edit pin numbers. |
| A6 | answer | The C3 clock crossing is a documented asynchronous crossing, synchronised with a two-flop synchroniser into the reference clock domain. | carried | changed | lost | lost | summary | all kept | rtl/freq_meter_core.sv:3: //  * clk_c3 is counted after a two-flop synchroniser and edge detect in clk_ref; LED 0 counts |
| A7 | answer | The specification does not describe either clock as an MMCM/PLL output or a clock-mux input, so the related and exclusive cases do not apply | carried | carried | lost | lost | spec | MMCM (dropped / dropped); PLL (dropped / dropped) | design.xdc:10: # LEDs and sfp_tx_disable are static human-visible/slow outputs: no timing relation, so output delay of 0 |

## Not elicited (in the hidden spec, never given to the agent)

- START written while BUSY is ignored and does not restart the gate. START written when GATE_LEN has been set returns BUSY=1 within 2 register-clock cycles and DONE=0 at once.
- DONE is set when the last reference cycle of the gate has been counted and COUNT and GATE_ACTUAL hold the final results in the same clock; DONE stays set until the next accepted START.
- COUNT is the number of rising edges of the 25 MHz C3 clock seen in the gate, counted after a two-flop synchroniser into the reference clock domain; plus or minus 1 edge is accepted. COUNT is 32 bits a
- MEAS_DONE increments by one on every completed measurement, wraps at 32 bits.
- LED 0 toggles every 12,500,000 cycles of the C3 clock and LED 1 every 78,125,000 cycles of the reference clock, only while LED_EN is 1; with LED_EN 0 both are 0.
- sfp_tx_disable is driven 1 from reset on, always. No GT transceiver channel is used. The design must meet timing at 156.25 MHz with no unconstrained clock crossing; the C3 clock crossing is a document
- Names and files: the top-level module is named `p1_clkmeter_top` in `rtl/p1_clkmeter_top.sv`; the register-port core (the logic behind the `h_*` port, with no vendor primitive) is a separate module na
