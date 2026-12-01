# Brief 259: an optional soak mode for stage 9

Soak mode puts a small wrapper between a design's register bus and its core. The wrapper draws pseudo-random register operations, applies them to the core on the board, and folds every value the core returns into a 32-bit signature. The host computes the same signature from a reference and compares. It was built by hand first on the p3 CRC engine (`pilots/209/p3_crc_engine`, KR260), then added to stage 9 as an opt-in (`--soak on`, default off) that writes the same pieces with no model call. Nothing here was run on a board: the bitstream is built and the board run plan is written for the owner. Weekly usage 19 % at the start (`usage_check.sh`).

Why: a short stage-9 check (`agent/graph/run.py`: "keeps LED duty and any soak short") cannot reach a 32-bit counter's wrap, which a 100 MHz board reaches in minutes and simulation never does (brief 255's seed). The RISC-V lane's board soak of its RV32 core found a real core bug directed tests missed, and also a fault in the reference model, so a triage step is part of the mode.

## Headline

- **The RTL signature equals the references.** In Icarus, the wrapper plus the p3 core give the same signature as three independent references (a `zlib`-based Python reference written from the specification, the design's own `model.py`, and a C reference written from the specification) for 11 runs over several seeds, three INIT rates and two counter widths; the folded reads match one for one, and a checkpoint taken in the middle of each run equals the reference's signature at that count (`sim_signatures.json`, `all_equal: true`).
- **A planted fault is caught only where the wrap is reached.** With BUSY_CYCLES saturating at its maximum instead of wrapping (counter width reduced to 8 bits so simulation reaches the wrap), 3000 operations give a different signature from the reference for both seeds; the first wrong read is a BUSY_CYCLES read (255 against the wrapped value). 100 operations, which stay under 256 pushes, do not see it (`fault_catch.json`). That is the case for the mode: the fault is invisible to a short run.
- **The full-width wrap is for the board.** Per operation the reference measures 0.468 BUSY_CYCLES and 1.687 BYTE_COUNT increments (`op_rates.json`). At one operation per 4 clocks at 100 MHz (25 million a second) BYTE_COUNT wraps after about 102 s and BUSY_CYCLES after about 367 s of a run with INIT off. The wrap plan (3 seeds of 25 billion operations, about 17 min each) wraps BUSY_CYCLES about 2.7 times and BYTE_COUNT about 9.8 times per seed. Simulation does about 1,500 operations a second (`speeds.json`), so it never gets there: a reduced counter width parameter (`CNT_W`, default 32 = the unchanged design) stands in for it in simulation.
- **Agent integration, no model call, no new request.** With `--soak on`, stage 9 writes `soak/` (wrapper, the design's top with the wrapper in it, `ops.json`, `host_soak.py`, `SOAK.md`) and a `SOAK` section in `BRINGUP.md`; with it off nothing is written. The model's requests at stage 9 are byte-identical with soak on and off (a test compares them), so there is no new request golden and no knowledge-bank PR. The mode comes from the register map, never touching the common map's ID and BUILD.
- **Soak bitstream built, not programmed (Vivado 2026.1, xck26, 100 MHz).** Setup slack 3.659 ns, hold 0.016 ns, no failing endpoint; 1226 LUT and 1116 FF in all, of which the wrapper is 1064 LUT and 503 FF (the 78-bit by 16-slot table, the 64-bit counters and the registers), the CRC core 94 LUT and 189 FF, `jtag_bus` 66 LUT and 413 FF; 0.458 W total on-chip, junction 43.4 C at 40 C ambient with no heat sink (limits on wall power: 2.0 W, 85 C). The build ran 386 s at 2 threads in heavy slot 2 under a 6 GB cap (peak 4220 MiB resident, 3556 MiB anonymous; 4G was declared, so the declared peak was a little low). One report gate fails, and it is not about the wrapper: `exceptions_clean` (EXC-IGNORED), because line 14 of the agent's own `design.xdc` (`set_false_path -to $LEDS`) is totally overridden by the false path above it; the bitstream was written anyway. `jtag_bus` also draws 40 `CDCM-MTBF-LOW` advisories (MTBF reported UNDEFINED, not a gate). The BUILD register of this bitstream reads 0xA87631FE.

## What was built

| Piece | File |
|---|---|
| Wrapper RTL (xorshift64 stimulus, 16-slot operation table, signature register, checkpoint latch, host registers at 0x800) | `flow/soak_rtl/soak_wrap.sv` |
| The signature, operation stream, host loop, triage, directed test | `flow/soak.py` |
| Generator for stage 9 (table from `spec.yaml`, the top with the wrapper in it, `ops.json`, host script, `SOAK.md`) | `flow/soak_gen.py`, `agent/graph/run.py` `write_soak`, `agent/__main__.py` `--soak` |
| p3 instance: core with a counter-width parameter, generated soak top, references (Python, C), board script | `pilots/209/p3_crc_engine/soak/` |
| Board run plan | `pilots/209/p3_crc_engine/soak/RUNBOOK.md` |

The signature: each operation takes 4 clocks (drive, release, wait, fold). A read's value is folded into a 32-bit register (shift left, feed back the CRC-32 polynomial, XOR the data). The generator is xorshift64 (13, 7, 17), seeded over the register bus (a seed of 0 is replaced by a constant). The table has 16 slots; slot index is the generator's low four bits, the data are the high 32 bits ANDed and ORed with the slot's masks, and a rare slot (p3's INIT) fires only when generator bits 31:16 ANDed with the host's mask are all zero, or never when bit 31 of the mask is set. The wrapper resets the core at the start of each run, so every run starts from the reset state the reference starts from.

Mismatch triage (`flow.soak.triage`): the board repeats itself or not; the RTL in simulation with the same seed equals the references or not; the references agree or not. The outcomes are `pass`, `board_fault`, `design_bug`, `reference_fault` and `unresolved` (tests cover each, with a fake board). A run with checkpoints also says in which window of operations it first went wrong, and `directed_test` writes the operations of the seed up to a count, with the value each read must give, as a JSON file and a pytest file that replays on a mock bus, a simulation or the board.

## Known gaps and limits

- **Not run on a board.** No board result of any kind exists; the 0-mismatch statements in `RUNBOOK.md` are what a pass would support, not something shown. The owner's yes is needed for a smoke run, and separately for an unattended soak.
- **The reference is checked against RTL only at short length.** The C reference (about 93 million operations a second) is what a board run is compared with; it equals the Python references on the lengths simulation can reach (tests: several seeds, widths and INIT rates), not at 25 billion operations.
- **Simulation reaches about 1,500 operations a second.** A mismatch past the first 100,000 operations cannot be re-simulated at full width; wrap bugs are re-simulated at a reduced counter width, which shows the mechanism, not the signature. The triage then reports `unresolved` when it has no simulation to compare with.
- **The table is one operation every 4 clocks, never back to back.** The design's one-word-per-clock path with consecutive pushes (p3's headline requirement) is not exercised by the soak; the spec-test bench and `hw_checks` cover that. A burst mode would put it on the board.
- **The envelope is the register map's.** The table never writes TAIL_LEN above 3, an unmapped address or a reserved bit, so out-of-envelope behaviour (writes the spec says are ignored) is not soaked. The generated table is a heuristic from `registers.map` (access, a `N:0` field width, "self-clearing" text); a design that needs sequencing (a protocol, a handshake, an input stream) needs a `soak:` stanza in `spec.yaml`, or hand work, as p3's table was written by hand and checked in tests to match the generator's form. The generator was run on p3 only; it is not shown on other designs.
- **Register-bus designs only.** A UART board or a design whose core has no `h_we`, `h_re`, `h_addr`, `h_wdata` port is not wrapped (`soak/status.json` says why).
- **The reference for the agent's generated host script is the design's own `model.py`.** That is the self-checking the brief warns about; `SOAK.md` prefers an independent reference and p3's hand build has one (the Python and C references from the specification). The mode does not write an independent reference.
- **The generated top file replaces the design's top in a soak build and duplicates its support modules** (for example `reset_gen`): a soak build must use the generated file instead of the original, not both. `soak/ops.json` names the replaced file.
- **Counter-width parameter** is a hand edit of p3's core (`make_soak.py`); the agent does not add one to a design. Without it the wrap is reached on the board only.
- **No timing claim beyond the build's.** A soak at the build's clock says nothing about other clocks, temperatures or boards.
- A fault the table never draws, a fault only the host's bus path sees, and a fault that needs a long history are not bounded by the "rule of three" figures in `RUNBOOK.md`.
- Merge note: this PR adds one entry to `site/changes/changes.yaml` and one line to `site/changes/merged_prs.json`; brief 258 edits the same two files.

## Records

- `sim_signatures.json`: every simulated run (seed, count, INIT rate, counter width): RTL signature, each reference's signature, trace equality, the mid-run checkpoint.
- `fault_catch.json`: the planted saturating counter, caught at 3000 operations and not at 100.
- `op_rates.json`: per-operation increments, seconds to each wrap on the board, wraps per plan.
- `speeds.json`: the C reference's and the simulation's operations per second.
- `build_p3_soak.json`: the soak build (timing, utilisation by module, power, memory, the failing gate and why, the bitstream's SHA-256 and USR_ACCESS; the bitstream itself is not committed).
- Tests: `flow/tests/test_259_soak.py` (22: operation stream, generator, host, triage, checkpoints, directed test, the board script on a fake bus, C reference equals Python), `flow/tests/test_259_soak_rtl.py` (5, Icarus: signatures at widths 8 and 32, INIT never and frequent, the planted fault, the checkpoint), `agent/tests/test_259_soak_stage.py` (4: stage 9 with soak on and off, a top the generator does not understand, the flag). CI step "Soak mode (brief 259)".
- Docs: `docs/agent.md`, "Soak mode". Board plan: `pilots/209/p3_crc_engine/soak/RUNBOOK.md`.

## Reproduce

- Tests: `FDA_PROMPTS_DIR=<KB checkout at dc55feb>/prompts <repo venv>/bin/python -m pytest flow/tests/test_259_soak.py flow/tests/test_259_soak_rtl.py agent/tests/test_259_soak_stage.py` (Icarus 12, cocotb 2.0.1, gcc).
- The p3 soak RTL: `python pilots/209/p3_crc_engine/soak/make_soak.py` from the repo root (rewrites `soak/rtl/` from run3's design; a test checks the checked-in files equal its output).
- The simulation records: `python pilots/209/p3_crc_engine/soak/make_records.py` (about a minute).
- The build: `flow/run_vivado.sh pilots/209/p3_crc_engine/soak base` in a heavy slot (`_handoff/take_heavy_slot.sh`, a Vivado impl text with `peak 5G`), then `python3 pilots/209/p3_crc_engine/soak/make_build_record.py`.
- Soak pieces for any register-bus design: `python -m agent run <spec> --soak on`, or `flow.soak_gen.write_pieces(design_dir, spec, top)`.
