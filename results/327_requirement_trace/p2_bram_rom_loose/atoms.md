# p2_bram_rom_loose: statements not carried at the last stage reached

Customer: the model oracle (simulated). `n/a` = the statement came in the request, so it did not pass the interview or the summary. Evidence is the line the decision rests on (file:line); a statement judged lost shows the best partial line, if any.

| Id | Source | Statement | Interview | Summary | Spec | Build | First change | Named items (spec / build) | Build evidence |
|---|---|---|---|---|---|---|---|---|---|
| R3 | request | The host reads and writes both memories one word at a time through an address register, with an optional auto-increment. | n/a | n/a | carried | lost | build | all kept | tests/p2_mem_march_bench.py:437: new one (both are 'the addressed register'); only 'one of the two, then held' is assert |
| R4 | request | It counts the words that read back wrong, and remembers the address of the first one. | n/a | n/a | carried | lost | build | all kept | rtl/p2_mem_march_core.sv:1: // Register core: common map, ROM, RAM, March C- engine, LEDs. One clock domain (clk). |
| R11 | request | 0x024 MARCH_PASSES RW number of passes, 1 to 65,535 | n/a | n/a | carried | changed | build | 65,535 (verbatim / dropped) | tests/p2_mem_march_bench.py:11: - START written while BUSY; MARCH_PASSES readback of 0. |
| R14 | request | 0x030 MARCH_FIRST_ERR RO address of the first wrong word, 0xFFFFFFFF if none | n/a | n/a | carried | changed | build | MARCH_FIRST_ERR (verbatim / dropped) | tests/p2_mem_march_bench.py:32: MARCH_ERRS, MARCH_FIRST = 0x2C, 0x30 |
| R16 | request | Then it writes and reads back some patterns, runs the March test for 200 passes with no fault (zero errors expected), and runs it for 3 pass | n/a | n/a | carried | lost | build | all kept | tests/p2_mem_march_bench.py:635: async def test_march_passes_zero_runs_one(dut): |
| R17 | request | Afterwards the RAM must hold all zeros, which is where March C- leaves it. | n/a | n/a | carried | changed | build | all kept | rtl/p2_mem_march_core.sv:5: //  - the RAM must hold zeros after the run, but background 1 ends all-ones and the pass mus |
| R18 | request | There is no UART on this board. | n/a | n/a | carried | lost | build | all kept | rtl/p2_mem_march_top.sv:1: // Board top: power-on reset, JTAG register bus, register core, constant SFP tx disable. |
| R26 | request | 0x004 BUILD RO the bitstream's USR_ACCESS word (the USR_ACCESSE2 primitive); I check it against the build record before every test | n/a | n/a | carried | changed | build | USR_ACCESS (verbatim / paraphrased) | rtl/p2_mem_march_core.sv:29: localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, |
| R28 | request | The board is the Kria KR260 (K26). | n/a | n/a | carried | changed | build | all kept | design.xdc:2: ## (kr260-pins.xdc). Pins and I/O standards are the board's; do not edit pin numbers. |
| R30 | request | The 25 MHz clock is the C3 pin. | n/a | n/a | carried | lost | build | 25 MHz (verbatim / dropped) | design.xdc:4: set_property -dict { PACKAGE_PIN C3   IOSTANDARD LVCMOS18 } [get_ports { clk }];  # clk_25 |
| A1 | answer | One pass consists of March C- run with the all-zero background and then with the all-one background, so each pass is both backgrounds. | carried | changed | changed | lost | summary | all kept | rtl/p2_mem_march_core.sv:5: //  - the RAM must hold zeros after the run, but background 1 ends all-ones and the pass mus |
| A3 | answer | Each pass counts one error in MARCH_ERRS, so 3 passes give 3 errors. | carried | changed | carried | lost | summary | error (verbatim / dropped) | tests/p2_mem_march_bench.py:32: MARCH_ERRS, MARCH_FIRST = 0x2C, 0x30 |
| A4 | answer | MARCH_FIRST_ERR is set to 5 (on the first pass). | carried | carried | carried | lost | build | MARCH_FIRST_ERR (verbatim / dropped) | rtl/p2_mem_march_core.sv:46: logic [31:0] first_err = 32'hFFFFFFFF; |
| A5 | answer | The proposed default is wrong on the address and on MARCH_FIRST_ERR, and the spec does not say it is the first read of each pass. | carried | carried | carried | lost | build | MARCH_FIRST_ERR (verbatim / dropped) | rtl/p2_mem_march_core.sv:46: logic [31:0] first_err = 32'hFFFFFFFF; |

## Not elicited (in the hidden spec, never given to the agent)

- MEM_ADDR is 10 bits; the upper bits of a write are ignored and read as 0. With AUTOINC, MEM_ADDR wraps from 1023 to 0.
- ROM_DATA read returns the word at MEM_ADDR in the same two-clock read latency as any register; writes to ROM_DATA are ignored. A read of ROM_DATA with AUTOINC increments MEM_ADDR after the data is cap
- A RAM_DATA write with AUTOINC stores at the old MEM_ADDR and then increments; a RAM_DATA read does the same for reads.
- MARCH_PASSES of 0 is treated as 1; the register keeps the value written (the pass count used is max(1, value)). Values above 65,535 cannot be written (16 bits).
- START while BUSY is ignored. START clears MARCH_ERRS, MARCH_FIRST_ERR (to 0xFFFFFFFF), passes completed and DONE. BUSY is high for the whole test, DONE rises when the last pass has finished and BUSY f
- A host access to RAM_DATA while the march test is BUSY is ignored (writes) or returns 0 (reads); the test owns the RAM then. MEM_ADDR can still be written.
- INJECT_FAULT makes the test see one wrong word per pass at address 5; that error counts in MARCH_ERRS and, on the first pass, sets MARCH_FIRST_ERR to 5. The fault is injected only in the checker's com
- March C- is: up(w0); up(r0,w1); up(r1,w0); down(r0,w1); down(r1,w0); down(r0), with the all-zero background and then the all-one background as the data.  One pass is both backgrounds.
- The memory clock is the register bus clock. Block RAM read latency is 1 clock; the bus read data is registered so that h_rdata is valid 2 clocks after h_re.
- Names and files: the top-level module is named `p2_bram_rom_top` in `rtl/p2_bram_rom_top.sv`; the register-port core (the logic behind the `h_*` port, with no vendor primitive) is a separate module na
