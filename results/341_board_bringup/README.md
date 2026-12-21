# 341: hardware bring-up of an agent-built design, run on the KR260 on 21 December 2026

The agent-built design `p2_bram_rom` run 1 (brief 333, attempt 2, run `20261219-142756-ef3a`) was brought up on the board on 21 December 2026 and **passed**: programmed into SRAM (volatile, over JTAG, to the one cable selected by its serial), 34 of 34 register-bus checks true, the design still answering at the end, 123.8 s in all. The record is [p2_bram_rom_r1/p2_bram_rom_r1_bringup.json](p2_bram_rom_r1/p2_bram_rom_r1_bringup.json). [BRINGUP.md](BRINGUP.md) is the plan the run followed (what is loaded, what each check measures); [PREREG.md](PREREG.md) is the pre-registration and its two amendments; [P5_ATTEMPT1_NOTE.md](P5_ATTEMPT1_NOTE.md) is the p5 run that stopped at stage 2 first.

## What ran, and how

- **Bitstream:** `build/base/p2_bram_rom_top.bit`, SHA-256 `e46b76100d448bd5bf7ffc5e4a15a0f14a92c5c1f67d499648d07ff7dd3f3b73`, build stamp `4df55e39`, USR_ACCESS read back over JTAG `0x970a5669` equal to the build record. Part xck26, Vivado 2026.1.
- **How:** the planner ran the agent's own bring-up command directly at the owner's request, `flow/bringup.py <design> --board kr260 --cable-serial <from the local board file> --results-dir <design>/build/bringup`, at 15:35 to 15:38, **not through the agent's own resume**. The owner had approved at 15:28 and the agent's `resume` consumed the approval without recording it (no `hw_approval.json`), re-ran the stage-9 work and paused again, with the board untouched. That is a bug in the resume, recorded as brief 348. The bring-up command is the same code the resume would have called, so the steps and checks are the agent's; only the way it was started differs.
- **First attempt, refused:** at 15:35:45 the command was refused before touching the board because it had no `--cable-serial` (the cable is selected by serial, never the first target). The refusal is kept in [p2_bram_rom_r1/runs/refused_no_cable_serial_153545.json](p2_bram_rom_r1/runs/refused_no_cable_serial_153545.json).

## Result

| Step | Result |
|---|---|
| discover | pass (the cable is opened by serial in `bus_checks`) |
| power gate (`power_ok`, wall power) | pass: 0.357 W on-chip against the 2.0 W limit, junction 42.6 C against 85 C |
| program_base | pass: SRAM only, DONE pin high, 90 s (programming 62.8 s), build stamp equals the build record |
| bus_checks | pass: 34 of 34 (ID, build stamp, scratch patterns, reset values, RAM power-up contents, ROM contents, auto-increment, March test with and without fault injection) in 16.7 s |
| lab_instruments | pass (the design has no instrument steps) |
| still_alive | pass: ID, build stamp and the scratch sentinel unchanged at the end |

Operating conditions (XADC through JTAG at programming time, latched since configuration): die temperature at most 31.5 C (limit 85 C), VCCINT 0.712 to 0.717 V, VCCAUX 1.791 to 1.797 V, VCCBRAM 0.845 to 0.850 V: **inside** the recommended operating conditions (AMD DS925 v1.30 table 2, speed grade 2LV). The XADC samples at about 1 MSPS across channels, so nanosecond supply droop is not visible to it.

## Caveats

- **One design, one run (n = 1).** It shows that the path from an agent-built bitstream to a passing board bring-up works once. It is not a rate.
- **The 34 checks are the agent's own**, written from its own model, so a check can share the model's reading of the request. They sample five RAM words and four ROM words rather than sweeping all 1,024 words.
- **The clean March test ran one pass, not the 200 that REQ-15 and REQ-15b ask for.** `hw_checks.py` writes `MARCH_PASSES = 0` for the clean run, which runs one pass (status `0x00010002`, 1 pass done); the fault-injected run does three passes (status `0x00030002`). The brief 343 side finding called this "4 passes" at simulation scale; on the board the status word shows 1. The request's 200-pass run and full word sweep are not yet run on the board.
- The cable serial is recorded masked (last four characters). The Vivado logs the run kept contain the full serial and local paths, so they are not committed.
- The earlier agent-built design (t1, 2 November 2026) is recorded in `results/f2/agent_luna_05c2_run7_bringup.json`: 3 of 3 serial-link tests passed, logic-analyser captures failed.

## Records

[p2_bram_rom_r1/p2_bram_rom_r1_bringup.json](p2_bram_rom_r1/p2_bram_rom_r1_bringup.json) (the passing run), [p2_bram_rom_r1/runs/refused_no_cable_serial_153545.json](p2_bram_rom_r1/runs/refused_no_cable_serial_153545.json) (the refused first attempt), [BRINGUP.md](BRINGUP.md), [PREREG.md](PREREG.md), [P5_ATTEMPT1_NOTE.md](P5_ATTEMPT1_NOTE.md), `p5_async_fifo/run5/` (the p5 attempt's run record, summary, trace and calls). The p2 run directory itself belongs to brief 333 and is not copied here.

## Reproduce

The bring-up: from the p2 run directory of brief 333 (`runs/20261219-142756-ef3a/p2_bram_rom_r1`), with the board attached and powered on wall power, `python flow/bringup.py <design> --board kr260 --cable-serial <serial from the local board file> --results-dir <design>/build/bringup`. It loads SRAM only. The bitstream hash is `sha256sum` of `build/base/p2_bram_rom_top.bit`; the power figure is `flow.hw.power_ok(<build/base>, "kr260")`. The p5 attempt: from a worktree of main at `8c1128f6b`, with the pinned prompts checkout and the Claude Code 2.1.321 copy first on the path, run `results/341_board_bringup/run_one.sh p5_async_fifo 5` and then `python3 results/341_board_bringup/record_run.py <run dir> p5_async_fifo 5`.

## Known gaps and limits

One design and one run. The checks are the agent's own and shallow (see Caveats). The 200-pass March run and a full sweep of the ROM and RAM are not run. The agent's `resume` path to the board has not worked end to end (brief 348). The Vivado logs are not published.
