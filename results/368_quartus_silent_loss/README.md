# Brief 368: the Quartus flow stops when a constraint or an attribute is silently lost

No agent was run and no board was used. The gates and what each one judges are in
[docs/quartus_back_end.md](../../docs/quartus_back_end.md#silent-losses-brief-368); the seeded faults are under
[flow/quartus/proof/faults](../../flow/quartus/proof/faults) (f4 to f19).

No Quartus figures are published here (licence section 2.2.8).

## Known gaps and limits

* Synchroniser marking and MTBF are recorded and not judged.
* Design Assistant's A106 is recorded and not judged.
* The cut-bound and report checks were tried on designs with plain base clocks only, not with PLL or virtual clocks.
* `set_min_delay` is covered by the same rule as `set_max_delay` and has no seeded fault of its own.
* The gate replay exits 2: one kept run (`333a2_p2_bram_rom_r1`) has had files rewritten since the manifest was made.
  The replay's verdicts changed against its baseline: 0.

## Records

| File | What |
|---|---|
| [expect.yaml](expect.yaml), [gate_replay.txt](gate_replay.txt) | gate replay of the kept Vivado runs |

## Reproduce

From the repository root: the synthetic-report tests need no vendor tool, the replay needs the kept run folders, and the last command
builds one seeded fault with Quartus and is expected to fail its new gate.

```
python -m pytest flow/tests/test_368_quartus_silent_loss.py
python -m flow.gate_replay --expect results/368_quartus_silent_loss/expect.yaml
flow/run_vivado.sh flow/quartus/proof/faults/f4_bound_cut_by_group
```
