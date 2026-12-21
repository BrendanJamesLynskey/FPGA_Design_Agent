# Bring-up of an agent-built design on the KR260: p2_bram_rom run 1 (plan; run on 21 December 2026)

**Status: this is the plan written before the run. The run was made on 21 December 2026 and passed; the result is in [README.md](README.md).** The text below is unchanged from before the run, so its "not verified" and "will" wording is the pre-run state. This file says what the bring-up will load, what each pass check measures, what a failure looks like and how the approval and resume work. It is the plan the owner's board visit follows.

## What the design is

`p2_bram_rom_top` (design ID `0x20920001`): a 1,024-word by 32-bit ROM filled from a data file, a 1,024-word by 32-bit RAM that powers up holding `0xC0DE0000 + i`, an on-chip March C- memory test with a fault-injection bit, and the JTAG register bus used by every pilot design. It was built by the agent from a plain-language request (brief 333, pilot p2, run 1, Claude Code arm, KR260, part xck26). The user LEDs show `{done, busy}` and the SFP+ `tx_disable` pin is held at 1 (laser off). It reads no switch and uses no transceiver channel. The only clock is the 25 MHz board clock on pin C3.

Registers (from 0x010): MEM_ADDR, ROM_DATA, RAM_DATA, MEM_CTRL (bit 0 auto-increment), MARCH_CTRL (bit 0 start, bit 1 inject fault), MARCH_PASSES, MARCH_STATUS (bit 0 busy, bit 1 done, bits 31:16 passes done), MARCH_ERRS, MARCH_FIRST_ERR. The common map is ID at 0x000, BUILD (the bitstream's USR_ACCESS word) at 0x004 and SCRATCH at 0x008.

## What the bring-up loads

- One bitstream, `base/p2_bram_rom_top.bit`, SHA-256 `e46b76100d448bd5bf7ffc5e4a15a0f14a92c5c1f67d499648d07ff7dd3f3b73`. No ILA build exists for this design (a JTAG-bus design has none).
- **SRAM only** (volatile, over JTAG, to the one cable selected by its serial from the local board file, never "the first target"). No flash, no configuration memory, no eFUSE or BBRAM. Power-cycling the board returns it to its flash contents.
- Board on wall power, JTAG cable attached. No other cable or expansion card is needed.

## Readiness and the power gate (read from the run's records, no board contact)

| Check | Result |
|---|---|
| Stage gates 0 to 8 | all true (`gates_last`); final `build/base/gates.json` `pass: true` |
| `bringup_ready.json` | `ok: true`, no problems |
| `power_ok` (wall power, KR260) | pass: total on-chip 0.357 W against the 2.0 W limit; junction 42.6 C against 85 C (still air, no heat sink, 40 C ambient); rails vccint 0.135 A (limit 2.4), 1.8 V group 0.113 A (limit 0.38), vcco33 0.007 A (limit 1.9) |
| Timing after route | WNS +4.373 ns, WHS +0.015 ns, 0 failing endpoints (1,307 endpoints) |
| Size | 341 CLB LUTs, 628 registers, 2 block RAM tiles, 0 DSP |
| Open warning | one: 32 endpoints between the USR_ACCESS configuration clock and the 25 MHz clock are in an asynchronous clock group (the build stamp is static after configuration) |

`power_ok` is checked again by the flow immediately before programming.

## The steps and what each one measures

The transport is the JTAG register bus (the KR260 has no PL UART). Each step is recorded with pass or fail and its time; the first failure stops the run.

| Step | What it measures | Pass |
|---|---|---|
| discover | the cable with the recorded serial is present | one matching target |
| program_base | loads the bitstream into SRAM; reads USR_ACCESS back over JTAG | programmed, and the build stamp equals the build record |
| bus_checks | 34 register reads and writes (below) | every check true |
| still_alive | reads ID, BUILD and the SCRATCH sentinel written at the end of bus_checks | the design still answers with the same identity; a reset or brown-out would have cleared the sentinel |

The 34 bus checks:

- **Common map (3):** ID reads `0x20920001`; BUILD equals the build's USR_ACCESS word; SCRATCH reads back four patterns (`0xA5A5A5A5`, `0x5A5A5A5A`, `0xFFFFFFFF`, `0x0`).
- **Reset values (7):** MEM_ADDR 0, MEM_CTRL 0, MARCH_CTRL 0, MARCH_PASSES 1, MARCH_STATUS 0, MARCH_ERRS 0, MARCH_FIRST_ERR `0xFFFFFFFF`.
- **RAM power-up contents (5):** words 0, 1, 5, 511 and 1023 equal `0xC0DE0000 + i` before any write (this is the "block RAM contents survive configuration" claim).
- **ROM contents (4) and address behaviour (1):** words 0, 1, 2 and 1023 equal the data file; MEM_ADDR is unchanged by a ROM read with auto-increment off.
- **Auto-increment (4):** a three-word ROM read across the wrap (1022, 1023, 0) and the address wrap back to 1; RAM writes advance the address; RAM write then read-back of four patterns.
- **March test and registers (10):** three passes with fault injection give status "done, 3 passes", 3 errors, first error at address 5; START reads back 0 (self-clearing); the RAM reads zero afterwards (words 0, 5, 512, 1023); MARCH_PASSES keeps a written 0; a clean run reports done with 0 errors and first error `0xFFFFFFFF`; MARCH_PASSES reads back what was written.

## What a failure looks like

- **power_ok refuses:** the run stops before programming, with the figure and the limit named. Nothing is loaded.
- **discover fails:** no or more than one target on the cable, or the cable is busy. Check the cable, close any other Vivado hardware manager or `hw_server`, and retry; nothing was loaded.
- **program_base fails:** programming error, or the USR_ACCESS read-back differs from the build record (the wrong bitstream or a failed configuration). The step names which.
- **bus_checks fails:** the failing checks are listed by name with "got ... expected ..." values. Examples: ID wrong (the wrong design is loaded or the bus is not answering; reads return 0 or all ones), reset values wrong (the power-up reset did not run), RAM contents wrong (initial values not applied by the bitstream), March errors on a clean run (a real memory or clock problem).
- **still_alive fails:** the design reset or lost power between the checks.
- Any failure leaves the approval spent (it is single use), so a retry needs a new approval.

## How the approval and resume work

The run is paused at stage 9 ("awaiting the owner's approval to program the board"). The approval is a reply to that pause. It is recorded in the run's `hw_approval.json` with the bitstream's SHA-256 as shown above, is bound to that bitstream and used once. If the bitstream differs from the one approved, or the approval was already used, the board actions are refused and the stage asks again. Nothing here approves or resumes anything; the owner's exact commands are in a private hand-off file.

## What was verified, and what is not

- Verified from records, not from the board: the stage gates, the power gate, the timing summary, the readiness record, the bitstream hash.
- Not verified: anything on hardware. The 34 checks have not been run against the board. They were written by the agent from its own model and ran only against its own mock bus, so a check can share the model's reading of the request. The independent evidence is the board.
- Gap against the request: the request asked for a read of all 1,024 ROM and RAM words and a 200-pass March run with no fault. The agent's checks sample five RAM words, four ROM words and a clean run whose pass count is the MARCH_PASSES value left at 0, not 200 passes. A full sweep and the 200-pass run are not part of this bring-up.
- Known limits: the board's JTAG cable serial and the local board file are on the owner's machine and are not in any public record; the board's UART is not mapped (not needed).

## Records

The run directory is read-only for this brief. Its stage records, requirements report and gates are in the brief 333 worktree on the owner's machine and are not committed here. The p5 attempt that this brief tried first is in [P5_ATTEMPT1_NOTE.md](P5_ATTEMPT1_NOTE.md).
