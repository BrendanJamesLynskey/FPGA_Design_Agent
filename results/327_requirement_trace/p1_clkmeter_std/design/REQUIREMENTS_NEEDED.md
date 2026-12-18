# Requirements needed before this design can proceed

Requirements level: **standard** (from command line). The run stopped at the clarify stage; nothing was built.

5 question(s) need an answer or an explicit waiver. For each, either put the answer in the request (spec.md) and run again, answer it with `--interview on`, or record a waiver in `requirements_waivers.yaml` (question or id, value, who, when, why).

| Id | Risk | Question | The agent would have used | Why it matters |
|---|---|---|---|---|
| q4 | high | What is the register map (offset, width, reset value and access of every register)? | The map in registers.map, taken from the request table. | the register map is what host software and the test shell are written against |
| q6 | high | This design has no reset input. Is every reset a reconfiguration of the FPGA (the device is reprogrammed, so every register starts from its initial value), or does something restart the running design (then it needs a reset input)? | Every reset is a reconfiguration of the FPGA (reset model: reprogram): registers get initial values, control state included, and the design has no reset input. Record it in spec.yaml as reset: {model: reprogram}; a design that restarts while it runs is reset: {model: reset} with a reset port. | a reset's polarity, style or value decides the start-up state and the interface |
| q8 | high | This design has signals that cross between unrelated clocks, and every such crossing has a failure rate: a flip-flop that samples a changing signal can go metastable and pass a wrong value on. How long must a synchroniser run, on average, between failures (MTBF, in YEARS), for each chain or for the whole design? Answer like '1e9 years per chain' or '100 years for the whole design'. | 1e9 years per chain (a chain is one synchroniser on one crossing), checked after routing. | a clock frequency or source changes timing and every rate derived from it |
| q9 | high | This design has one-off events (a pulse, strobe, trigger or command) that cross between unrelated clocks. A pulse crossing loses a pulse that follows another too soon, so the design needs the CLOSEST SPACING of two such pulses on each crossing (from the start of one pulse to the start of the next). Answer with a time or a count, like '200 ns', '5 us' or '16 source clock cycles', for each crossing, or 'unknown' if pulses can come back to back. | unknown: pulses may come back to back, so each such event crosses by a counter (the source counts events, the destination sees the difference) or an asynchronous FIFO, never a pulse synchroniser. | a clock frequency or source changes timing and every rate derived from it |
| q11 | high | Is this a production build that must be hard to copy, read back or debug? A yes turns on: readback security and JTAG access to the system monitor and the BSCAN block off, no debug core or debug port in the built design, and system-monitor alarms wired to a latched safe shutdown; the build then fails a gate for each of these that Vivado's own outputs do not show. Bitstream encryption and authentication are requested too, but on a Zynq MPSoC (the KR260) they are boot-image steps that are yours: the record lists them as handed over, never as done. You keep the key: the agent never makes, stores or programs one (eFUSE and BBRAM are yours). Answer yes or no. | no | an interface or register map is what other code is written against |

Example waiver (`requirements_waivers.yaml`):

```yaml
waivers:
  - match: <question id or words of the question>
    value: agent's default accepted
    who: <your name>
    when: <YYYY-MM-DD>
    why: <the reason, at least a sentence>
```
