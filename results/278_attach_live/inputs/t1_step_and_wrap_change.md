# Change to the T1 LED dimmer and push-button counter: adjustable step and a wrap counter

This file is the whole definition of the change. Apply it to the design as it stands.

## 1. STEP register (new)

- Name `STEP`, byte offset 32 (0x20), access RW, 4 bits, reset value 1.
- A debounced up press adds STEP to COUNTER and a debounced down press subtracts STEP from COUNTER, both modulo 2^16.
  With STEP = 1 the design behaves exactly as before.
- Writing 0 is not allowed to stop the buttons: a write of 0 stores 1 (so a read after writing 0 returns 1). A write of a
  value from 1 to 15 stores it. Bits 31 down to 4 of a write are ignored and read as 0.
- UP_PRESS_COUNT and DOWN_PRESS_COUNT still go up by exactly one per accepted press, whatever STEP is.
- The existing priority rules do not change (clear beats up beats down; a shell write to COUNTER in the same clock as a
  press wins). CPU_RESETN sets STEP back to 1.

## 2. WRAP_COUNT register (new)

- Name `WRAP_COUNT`, byte offset 36 (0x24), access RO, 8 bits, reset value 0; a write is ignored and gives no error.
- It goes up by one (modulo 256) each time an up press carries COUNTER past 0xFFFF or a down press borrows it below 0.
  A shell write to COUNTER never counts as a wrap, and the clear button does not count either.
- Only CPU_RESETN clears it.

## 3. Worked examples (the tests must include them)

| COUNTER before | STEP | Press | COUNTER after | WRAP_COUNT change |
|---|---|---|---|---|
| 0x0000 | 1 | down | 0xFFFF | +1 |
| 0xFFFE | 3 | up | 0x0001 | +1 |
| 0x0002 | 5 | down | 0xFFFD | +1 |
| 0x0010 | 4 | up | 0x0014 | 0 |
| 0x0010 | 4 | down | 0x000C | 0 |
| 0xFFFF | 1 | up | 0x0000 | +1 |

- Writing 0 to STEP, then reading it, gives 1. Writing 0x1F gives 15 (only the four low bits are kept; 0x1F & 0xF = 0xF).
- Unmapped offsets above the two new registers behave as unmapped offsets do now.

## 4. Where it shows

- The register map in the spec, the model, the tests and the RTL all carry the two registers. Nothing else changes: no new
  pin, no new clock, the display, the PWM and the existing registers behave as before.
