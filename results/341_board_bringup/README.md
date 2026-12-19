# 341: hardware bring-up of an agent-built design, prepared (not yet run)

The board result is **not yet run**. See [BRINGUP.md](BRINGUP.md) for what will be loaded (p2_bram_rom run 1 of brief 333, SRAM only, SHA-256 `e46b76100d448bd5bf7ffc5e4a15a0f14a92c5c1f67d499648d07ff7dd3f3b73`), the pass checks and the approval. [PREREG.md](PREREG.md) is the pre-registration and its two amendments; [P5_ATTEMPT1_NOTE.md](P5_ATTEMPT1_NOTE.md) is the p5 run that stopped at stage 2 first (`p5_async_fifo/run5/` holds its records, `run_one.sh` and `record_run.py` its scripts).

## Records

[PREREG.md](PREREG.md), [BRINGUP.md](BRINGUP.md), [P5_ATTEMPT1_NOTE.md](P5_ATTEMPT1_NOTE.md), `p5_async_fifo/run5/` (the p5 attempt's run record, summary, trace and calls). The p2 run directory itself belongs to brief 333 and is not copied here.

## Reproduce

The p5 attempt: from a worktree of main at `8c1128f6b`, with the pinned prompts checkout and the Claude Code 2.1.321 copy first on the path, run `results/341_board_bringup/run_one.sh p5_async_fifo 5` and then `python3 results/341_board_bringup/record_run.py <run dir> p5_async_fifo 5`. The bitstream hash is `sha256sum` of `build/base/p2_bram_rom_top.bit` in the 333 run directory; the power figure is `flow.hw.power_ok(<build/base>, "kr260")`.

## Known gaps and limits

No board result exists. The 34 bus checks are the agent's own and sample the memories rather than sweeping all 1,024 words or running 200 March passes. The p5 attempt is one draw (n = 1). See [BRINGUP.md](BRINGUP.md) for the full list.
