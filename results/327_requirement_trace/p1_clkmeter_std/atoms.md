# p1_clkmeter_std: statements not carried at the last stage reached

Customer: the model oracle (simulated). `n/a` = the statement came in the request, so it did not pass the interview or the summary. Evidence is the line the decision rests on (file:line); a statement judged lost shows the best partial line, if any.

| Id | Source | Statement | Interview | Summary | Spec | Build | First change | Named items (spec / build) | Build evidence |
|---|---|---|---|---|---|---|---|---|---|
| A3 | answer | Clamped, not rejected. | carried | carried | changed | not reached | spec | clamped (verbatim / not reached); rejected (dropped / not reached) |  |
| A9 | answer | It does not say whether any other clock pair is related or exclusive, and it does not state the general 'no common source' rule in the propo | carried | changed | lost | not reached | summary | all kept |  |

## Not elicited (in the hidden spec, never given to the agent)

- START written while BUSY is ignored and does not restart the gate. START written when GATE_LEN has been set returns BUSY=1 within 2 register-clock cycles and DONE=0 at once.
- DONE is set when the last reference cycle of the gate has been counted and COUNT and GATE_ACTUAL hold the final results in the same clock; DONE stays set until the next accepted START.
- COUNT is the number of rising edges of the 25 MHz C3 clock seen in the gate, counted after a two-flop synchroniser into the reference clock domain; plus or minus 1 edge is accepted. COUNT is 32 bits a
- MEAS_DONE increments by one on every completed measurement, wraps at 32 bits.
- LED 0 toggles every 12,500,000 cycles of the C3 clock and LED 1 every 78,125,000 cycles of the reference clock, only while LED_EN is 1; with LED_EN 0 both are 0.
- sfp_tx_disable is driven 1 from reset on, always. No GT transceiver channel is used. The design must meet timing at 156.25 MHz with no unconstrained clock crossing; the C3 clock crossing is a document
- Names and files: the top-level module is named `p1_clkmeter_top` in `rtl/p1_clkmeter_top.sv`; the register-port core (the logic behind the `h_*` port, with no vendor primitive) is a separate module na
