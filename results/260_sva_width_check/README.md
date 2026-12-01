# Brief 260: a width check on generated assertions

This folder holds the back-test of a deterministic width check for the assertions that `flow/sva_req.py` has a model write from a requirement (brief 218, backlog item oo part 2). The check is code in `flow/sva_width.py`, called from `expr_problems()`, and needs only the port widths of the RTL module the property is about. Over every committed generation (39 property records) it flags 0 properties, so it flags none of the 13 that proved or bounded-checked OK; its rules are shown to work by test fixtures, not by a real model mistake, because no committed generation contains one.

## What the check does

| Rule | A property is refused when |
|---|---|
| select | a bit-select or part-select with plain numbers lies outside `[width-1:0]` of the port (`h_rdata[40]` on 32 bits), or a part-select is written the wrong way round |
| literal | a sized literal's value does not fit its own size (`4'hFF`, `8'd300`) |
| compare | a bare port (or `$past(port)`, `$past(port, n)`) is compared with `== != === !== < <= > >=` against a sized literal of another size than the port (`h_addr == 8'h08` on 12 bits), or against an unsized or unsized-based literal whose value cannot fit the port (`h_addr < 5000` on 12 bits: the comparison is constant) |

A refused property takes the path of a name that is not a port: `parse_generation` returns no property and the reason, and `process` records the row `unusable` with that reason. No model request changes (the reason is not fed back to a model and no prompt changed), so there is no new request golden and no knowledge-bank PR.

## Records

- `backtest.py`: the back-test. It reads the 12 evidence files of brief 218 (`results/218_coverage_sva/partA/as_run` and `post_hoc_replay`: 6 pipeline runs on 3 pilot designs) and the recorded replies of the brief 227 freqmeter fixture (`flow/tests/fixtures/readiness/freqmeter/replies.json`). Port widths are the RTL's, read as `effective_spec` reads them.
- `backtest_rows.csv`: one row per property record: source, design, requirement id, the run's status, ante, cons, whether any rule flagged it, which rules, the reasons, and any construct skipped.
- `backtest_summary.md`: the counts. The back-test was committed before the checker was wired into `flow/sva_req.py` (commit `ecb23ea2`), so the result is not tuned to the rules.
- Tests: `flow/tests/test_260_sva_width.py`. Each rule has cases that were accepted before the wiring and are refused now (18 of its tests fail on the code before the change), a case for each construct that is skipped, and a test that all 13 committed properties that proved or bounded-checked OK still pass `parse_generation` against their pilot's RTL ports.

Back-test result (from `backtest_summary.md`): by rule, select 0, literal 0, compare 0. Among the committed records, the properties that read `h_addr == 12'h008`, `led == 2'b00`, `h_rdata == 32'h0` and `h_addr < 1024` all pass.

## Known gaps and limits

- **The corpus is small and clean.** 32 of the 39 records come from three pilot designs run twice (as run and replayed); the other 7 are one fixture's replies. All use a 12-bit address bus, 32-bit data and 2-bit LEDs, and none has a width error. A flag rate of 0 tells us the rules raise no false alarm there; it does not measure how often a model writes a width error.
- **Constructs the rules do not reason about, and skip without a guess**: a comparison with an expression on either side (`h_rdata == 32'hC0DE0000 + $past(h_addr, 1)`), a comparison of two ports, a concatenation or replication (`{}`), a select with a variable or indexed (`+:`, `-:`) range, a select on anything but a bare port, a `$past` of an expression, a parameter (it is not a port, so `expr_problems` already refuses it as an unknown name), and a port whose width is not a number. In the back-test, 4 records contain a skipped construct.
- A sized literal of a different size from the port is refused even when its value would zero-extend to the port's width without a change of meaning (`h_addr == 8'h08`); the brief asked for that rule, and a width the generator writes wrongly is a sign it misread the port.
- Signedness is not modelled; sizes and values are compared as unsigned bits. An unsized or unsized-based literal is counted by its value only (the LRM's 32-bit default size is not used).
- The widths are the RTL module's own, so a spec whose port list differs from the RTL is checked against the RTL.
- **Multi-clock assertions (part 1 of backlog item oo) are not covered.** This check does not look at clocks; a property across two clock domains is still handled only by the existing simulation-only rule.
- The rules refuse a property; they do not say it is right. A property that passes still goes to the back-translation, the code comparison and the prover.

## Reproduce

```
cd FPGA_Design_Agent
.venv/bin/python results/260_sva_width_check/backtest.py        # rewrites backtest_rows.csv and backtest_summary.md; no model, no heavy job
FDA_PROMPTS_DIR=<KB checkout at the commit in agent/core/prompts_pin.json> .venv/bin/python -m pytest flow/tests/test_260_sva_width.py flow/tests/test_218_sva_req.py
python3 flow/doccheck.py --check --strict
```

No model call, no heavy slot, no Vivado: all of it is code over committed files.
