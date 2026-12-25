# Requirements needed before this design can proceed

Requirements level: **standard** (from command line, raised to standard by production_secure or the verification profile). The run stopped at the clarify stage; nothing was built.

3 question(s) need an answer or an explicit waiver. For each, either put the answer in the request (spec.md) and run again, answer it with `--interview on`, or record a waiver in `requirements_waivers.yaml` (question or id, value, who, when, why).

| Id | Risk | Question | The agent would have used | Why it matters |
|---|---|---|---|---|
| q1 | high | What is the register map (offset, width, reset value and access of every register) of the processor's peripherals, such as LED, timer and uptime? | LED_REG at 0x00, TIMER_CTRL at 0x04, TIMER_MS at 0x08, each 32 bits wide, as in the registers map. | the register map is what host software and the test shell are written against |
| q2 | high | Is the reset button the only reset, and is the release synchronised inside the design? | CPU_RESETN is the only reset, asserted asynchronously and released synchronously to CLK100MHZ. | a reset's polarity, style or value decides the start-up state and the interface |
| q5 | high | In "no single interval is off by more than 2", what is the unit? | 2 board clock cycles (20 ns). | a rate, delay or latency target is a requirement the tests check |

Example waiver (`requirements_waivers.yaml`):

```yaml
waivers:
  - match: <question id or words of the question>
    value: agent's default accepted
    who: <your name>
    when: <YYYY-MM-DD>
    why: <the reason, at least a sentence>
```
