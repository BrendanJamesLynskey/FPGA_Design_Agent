# Brief 460, part A: the routed netlist answers what the rule check on the RTL finds

No agent was run and no board was used. Design Assistant's crossing rules D101 and D103 read the RTL's structure on a stand-in family and also name crossings of right
designs. Their findings are now open after synthesis and answered by the design's own routed netlist; how each answer is used is in
[docs/quartus_back_end.md](../../docs/quartus_back_end.md#the-netlist-decides-brief-460). The seeded designs are under
[flow/quartus/proof/faults](../../flow/quartus/proof/faults) (f40 to f44 are new).

Data that crosses without a synchroniser of its own, behind a synchronised enable, looks the same in the netlist whether the sender keeps it still (`f35`, `f43`) or not
(`f41`, `f44`). It is answered by a simulation of the design's own bench with monitors that the flow writes
([docs](../../docs/quartus_back_end.md#data-held-by-an-enable-brief-460)): the first two pass and the others fail, with the sending clock faster and slower than the receiving one.

No Quartus figures are published here (licence section 2.2.8).

## Known gaps and limits

* For held data, a simulation shows the cases the bench runs, no more. The page of a run that passes says so.
* A load is seen when the receiving register changes, so loading the value that is already there is not seen.
* A right design fails until its bench runs the two clocks at unrelated periods and takes at least four values.
* A held register in VHDL, or one assigned in a concatenation, has no monitor and fails.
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
python -m pytest flow/tests/test_460_quartus_settle.py flow/tests/test_460_held_data.py
python -m flow.gate_replay --expect results/460_netlist_decides/expect.yaml
flow/run_vivado.sh flow/quartus/proof/faults/f40_enable_not_synchronised
```
