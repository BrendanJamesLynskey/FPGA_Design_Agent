# Brief 337A: a console on a MicroBlaze V, its tests and its reference build

A first software task for tier T4 ([pilots/337/mbv_console](../../pilots/337/mbv_console/README.md)): the customer specification, black-box tests written before
the design, a reference design built from source for the Nexys A7-100T, and seeded faults. The agent was not run on it and no board was used.

The reference passes all 15 tests. The first full run also found a fault in the bench: three tests wrote `\r` in SystemVerilog strings, which the language reads as
the letter r, so they never sent a carriage return. They were corrected and run again; CI now rejects that escape.

One test, `waiting_120`, was added on review, after the design existed. The specification says nothing is lost while up to 128 characters wait, but `back_to_back`
passes a design whose buffer holds only 64 (fault F10); `waiting_120` keeps about 120 waiting and fails it.

The grader is safe only for a design we trust. The design folder supplies `sim_build.sh`, which builds the test bench, and a design whose own code printed a
`RESULT ... PASS` line would be believed. Both must change before an agent's design is graded with it.

Brief 337B1 has since changed both (the grader builds the design itself), and `ref/build.sh`, used below, is gone: the reference is built by `flow/run_vivado.sh`
([results/337b1_softcpu](../337b1_softcpu/README.md)). The records here are as made.

## Measured

| Quantity | Value |
|---|---|
| Timing at the board clock (routed) | WNS 0.944 ns, WHS 0.116 ns; all gates pass |
| Resources | 2383 LUT, 1926 FF, 8 block RAM, 4 DSP |
| Power (vectorless, confidence Medium) | 0.143 W |
| Reference tests passed | 15 of 15, 214.8 ms of simulated time |
| Wall time of the first 14 tests, 4 at once | 10185.5 s |
| Wall time of the second run, 3 tests at once | 4307.3 s |
| Seeded faults that fail their named test | 17 of 18 |
| Behavioural model in xsim, out of reset | 40 us of simulated time in 83777 ms |
| Synthesised netlist in xsim, one run | 10 us of simulated time in 756 to 924 ms |

## Records

* [grade_reference.json](grade_reference.json): every test of the reference, its wall time and simulated time, and which run it was.
* [faults.json](faults.json): the 18 seeded faults, the test that caught each and what it reported.
* [build_reference.json](build_reference.json): the gates, timing, utilisation, DRC, CDC, methodology and power of the reference build, and what the gates said
  about the vendor IP.
* [speed_behavioural.log](speed_behavioural.log), [speed_netlist.log](speed_netlist.log): the wall time of fixed spans of simulated time (the second span of the
  first file, to 50 us, is the 40 us figure above).

## Reproduce

The first command builds the reference bitstream with Vivado 2026.1, the second grades the reference design in xsim, the third builds and grades each seeded fault.

```
pilots/337/mbv_console/ref/build.sh
cd pilots/337/mbv_console && python3 tests/grade.py ref --work /tmp/mbv --jobs 4
python3 faults/run_faults.py --work /tmp/mbv_faults
```

## Known gaps and limits

* Nothing was run on a board.
* The simulation is of the synthesised netlist: functional only. It needs Vivado, so CI does not run it.
* A self-test that does nothing and reports PASS cannot be told apart at the pins: that seeded fault (S1) passes the banner test, the only one run on it, and no
  test was added because spec.md gives nothing to test it against.
* A grade takes hours, on a PC shared with other work: too slow for a repair loop without fewer or shorter tests.
* The reset source scan did not read the body of the vendor block design's black-box wrapper, and the QoR assessment needs a higher licence tier.
