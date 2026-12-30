# Brief 458: clock crossings and timing exceptions judged on the Quartus flow

No agent was run and no board was used. The gates and what each one judges are in
[docs/quartus_back_end.md](../../docs/quartus_back_end.md#clock-domain-crossings-on-the-devices-own-netlist-brief-458); the seeded faults and their
harmless twins are under [flow/quartus/proof/faults](../../flow/quartus/proof/faults) (f20 to f39).

No Quartus figures are published here (licence section 2.2.8).

## Known gaps and limits

* The agent has not been run with the new gates or with the text that asks it to mark its synchronisers.
* No kept design of the agent on this board has two clocks, so the crossing gates were tried on the seeded designs only.
* Every seeded fault of `crossings_have_synchronisers` also fails an older gate, `post_synth_cdc_synchronised`; that older gate fails two right designs
  (`f25`, `f35`). The seeded faults of the other four gates passed every older gate, except `f26`.
* What the crossing gates do not judge is listed in the document above. Vivado's `report_cdc` covers more.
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
python -m pytest flow/tests/test_458_quartus_crossings.py
python -m flow.gate_replay --expect results/458_quartus_crossings/expect.yaml
flow/run_vivado.sh flow/quartus/proof/faults/f24_clocks_not_related
```
