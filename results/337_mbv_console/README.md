# Brief 337A: a console on a MicroBlaze V, its tests and its reference build

A first software task for tier T4 ([pilots/337/mbv_console](../../pilots/337/mbv_console/README.md)): the customer specification, black-box tests written before
the design, a reference design built from source for the Nexys A7-100T, and seeded faults. The agent was not run on it and no board was used.

## Measured

| Quantity | Value |
|---|---|
| Timing at the board clock (routed) | WNS 0.944 ns, WHS 0.116 ns; all gates pass |
| Resources | 2383 LUT, 1926 FF, 8 block RAM, 4 DSP |
| Power (vectorless, confidence Medium) | 0.143 W |
| Behavioural model in xsim, out of reset | 40 us of simulated time in 83777 ms |
| Synthesised netlist in xsim, one run | 10 us of simulated time in 756 to 924 ms |

## Records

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
* A self-test that does nothing and reports PASS cannot be told apart at the pins.
* The reset source scan did not read the body of the vendor block design's black-box wrapper, and the QoR assessment needs a higher licence tier.
