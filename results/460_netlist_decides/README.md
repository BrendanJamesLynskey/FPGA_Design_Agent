# Brief 460, part A: the routed netlist answers what the rule check on the RTL finds

No agent was run and no board was used. Design Assistant's crossing rules D101 and D103 read the RTL's structure on a stand-in family and also name crossings of right
designs. Their findings are now open after synthesis and answered by the design's own routed netlist; how each answer is used is in
[docs/quartus_back_end.md](../../docs/quartus_back_end.md#the-netlist-decides-brief-460). The seeded designs are under
[flow/quartus/proof/faults](../../flow/quartus/proof/faults) (f40 to f43 are new).

No Quartus figures are published here (licence section 2.2.8).

## Known gaps and limits

* Data held behind a synchronised enable is not judged: the netlist's paths are the same whether the sender keeps the data still (`f35`) or not (`f41`). A build with such a
  crossing can pass with that line in its list of checks not judged.
* A wrong crossing is reported after the fit, not after synthesis.
* A register that the device's synthesis renamed has no answer and fails, even in a right design.
* A register of a clock that launches more crossings than are listed (64 or more registers into one, or 20000 paths) fails too, even in a right design.
* Gray coding, and bits that meet again after separate synchronisers, are still judged by nothing on this flow.
* No agent run has used the change.
* The gate replay exits 2: one kept run (`333a2_p2_bram_rom_r1`) has had files rewritten since the manifest was made. Verdicts changed against its baseline: 0.

## Records

| File | What |
|---|---|
| [expect.yaml](expect.yaml), [gate_replay.txt](gate_replay.txt) | gate replay of the kept Vivado runs |

## Reproduce

From the repository root: the synthetic-report tests need no vendor tool, the replay needs the kept run folders, and the last command builds one seeded fault with Quartus
and is expected to fail `crossings_have_synchronisers`.

```
python -m pytest flow/tests/test_460_quartus_settle.py
python -m flow.gate_replay --expect results/460_netlist_decides/expect.yaml
flow/run_vivado.sh flow/quartus/proof/faults/f40_enable_not_synchronised
```
