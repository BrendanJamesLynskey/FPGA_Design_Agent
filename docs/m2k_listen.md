# Watching the board's UART with an ADALM2000 (M2K)

A second witness for a bring-up: while the host talks to the test shell on a DE10-Lite, the M2K listens to the two wires,
decodes them, measures the bit time and the levels, and saves the raw samples. It drives nothing.

**Not yet run on hardware.** The M2K has never been connected to this code. What has been checked: the library imports, the
"no device" case, and the decode and measurement on synthetic waveforms through a fake library
([test_365_m2k_listen.py](../hil/tests/test_365_m2k_listen.py)). Everything about the instrument itself below comes from
documents and source code, not from measurement.

## What it records

| Input | Board pin | Seen |
|---|---|---|
| digital 0 | Arduino IO0 (to the FPGA) | the request, 8 bytes |
| digital 1 | Arduino IO1 (from the FPGA) | the reply, 7 bytes; the bit time, hence the board clock |
| scope 1+ (1- on ground) | Arduino IO1 | high and low levels of a second reply |

For a read of DESIGN_ID on the elevator design the wire must carry `a5 01 00 00 00 00 00 01` and `5a 00 56 45 4c 45 1a`
([shell/PROTOCOL.md](../shell/PROTOCOL.md)).

## Electrical facts

Sources: the [ADALM2000 schematic, revision C](https://wiki.analog.com/_media/university/tools/m2k/devs/adalm2000_revc_schematic.pdf)
("sheet" below), Analog Devices' [reference manual](https://wiki.analog.com/university/tools/m2k/users/reference_manual),
the [HDL](https://github.com/analogdevicesinc/hdl/tree/main/projects/m2k) and
[kernel driver](https://github.com/analogdevicesinc/linux/blob/main/drivers/iio/logic/m2k-logic-analyzer.c) on their main
branches as read on 2026-12-23, and AMD DS187 v1.21 (the Zynq-7010 data sheet). Which board revision a given unit is was
not checked.

| Question | Answer |
|---|---|
| Digital supply | **Fixed 3.3 V.** The DIO pins go to Zynq bank 34, whose supply is the board's 3V3 rail (sheets 14 and 18). There is no settable digital supply, and V+/V- do not change it. An earlier comment in `hil/instruments/m2k.py` said otherwise and was wrong |
| Series parts | each DIO pin: a 220 ohm PTC (PRG18BB221MB1RB) in series, then Schottky clamps (DB3S406F0L) to 3V3 and ground (sheet 2) |
| Input thresholds | low at most 0.8 V, high at least 2.0 V (DS187, LVCMOS33). The manual calls the inputs 5 V tolerant: that rests on the PTC and clamps |
| Absolute maximum at the FPGA pin behind them | -0.40 V to VCCO + 0.55 V (DS187). No figure for the connector itself was found |
| Input load | leakage at most 15 uA and die capacitance at most 8 pF (DS187), plus the clamp diodes and the lead |
| At power-up | **The pins may drive low.** In the HDL the direction register has no power-up value (so output, data 0) and the driver sets all pins to input when Linux starts it. Read from source, not measured. After that they stay inputs until software changes them. During FPGA configuration weak pull-ups to 3.3 V may also be on (the pull-up select pin's resistor is not fitted, sheet 14) |
| Unpowered | the upper clamp leads to a dead rail: a high signal is pulled towards a diode drop through the 220 ohm (the manual says about 0.6 V) |
| Ground | every ground pin is the USB ground, so the PC's ground |
| Analogue inputs | each of 1+ and 1- is about 1 Mohm to ground through a passive divider (820 k, 200 k, 21 k: sheet 4), with 30 pF (product figure); +-25 V range, +-2.5 V in high gain. For a single-ended signal, 1- goes to ground |
| Time base | 100 MHz made from a FOX924B 20 MHz TCXO (schematic sheet 9, bill of materials): +-1.5 ppm initial, +-2.0 over temperature, +-0.3 over supply, +-1 a year |

The wire colours are in the manual's pinout figure. Digital 0 to 7 are pink, green, purple, brown, pink, green, purple,
brown, so a colour alone does not identify a wire.

### Series resistors on the taps: wanted

The MAX 10's inputs have an absolute maximum of 4.12 V. Nothing in the M2K can put more than about its own 3.3 V on a
digital wire, so that limit is not at risk from the digital pins. It is at risk from the M2K's **other** wires: W1/W2 reach
+-5 V and V+ 5 V. They stay unconnected.

The digital risk is current, not voltage: an FPGA output driving high into a pin that is driving low (start-up), or into an
unpowered M2K, sees only the 220 ohm (about 15 mA). With **10 kOhm** in each digital tap this is about 0.3 mA, at the MAX
10's 300 uA hot-socketing figure. 1 kOhm (the minimum) gives about 2.7 mA. The delay added, about 0.3 us, is the same for every edge of one direction, and the bit-time fit
allows a separate offset for rising and falling edges. The scope tap takes 1 kOhm: more would divide the level against the
1 Mohm input.

### Ground, and the order

The board, the UART adapter and the M2K all hang on one PC by USB, so their grounds are already joined; the header ground
wire gives the signals a short return and closes a loop that is harmless at 115200 baud. The one real trap: **the ground
clip is the PC's ground**, so it goes only to a GND pin.

Order: wire with all USB cables out, ground first; the M2K's USB; `check`; the board's USB; the adapter's USB. Unplug the
adapter, the board, then the M2K. The M2K starts first and stops last, so its start-up and its unpowered state never meet a
powered FPGA pin.

## Software, without root

`hil/m2k_install.sh` puts everything under `~/.local/opt/m2k` and checks each file's SHA-256:

| Part | Version | From | Licence |
|---|---|---|---|
| libm2k and its Python module | 0.9.1 | [Analog Devices' release](https://github.com/analogdevicesinc/libm2k/releases/tag/v0.9.1) | LGPL-2.1 |
| libiio | 0.25-4build2 | Ubuntu 24.04 archive | LGPL-2.1 |
| glog, gflags | 0.6.0-2.1build1, 2.2.2-2build1 | Ubuntu 24.04 archive | BSD-3-Clause |
| matplotlib, pyserial and their dependencies | [m2k_requirements.txt](../hil/m2k_requirements.txt) | PyPI | each its own, all permissive |

One step needs root, a udev rule ([93-m2k.rules](../hil/93-m2k.rules)); the script prints the command. The M2K also appears
as a USB drive and network port. Nothing here writes to it: **copy nothing onto the drive and accept no firmware update.**

## Running it

```
hil/m2k_env.sh python -m hil.m2k_listen check
hil/m2k_env.sh python -m hil.m2k_listen capture --out <new directory>
```

`capture` waits for a falling edge on digital 0 ("ARMED logic": send the read), records 2 ms at 100 MS/s (the request lasts
0.69 ms and the reply 0.61 ms; 10 ns per edge), then arms the scope on IO1 ("ARMED scope": send the same read again) and
records 1 ms at 10 MS/s. It writes `logic.bin.gz` (little-endian uint16 per sample, bit n is digital n), `scope.csv.gz`,
`record.json` and `plot.png`, and exits 0 for PASS, 1 for FAIL, 3 for a bench error. `--no-trigger` records at once.

| Check | Limit |
|---|---|
| bytes on IO0 and IO1 | exactly as above; no framing error, nothing cut off |
| FPGA bit time | 434 / 50 MHz (8.680 us) +-0.1 %. Wide on purpose: one count of the divider is 0.23 % |
| host bit time | 115200 baud +-1 % (the adapter's clock, not a board result) |
| high, low on IO1 | 2.4 to 3.6 V, -0.20 to 0.45 V (medians of settled samples) |

## What a user could get wrong, and known gaps

- The reported clock is the board's oscillator as seen by the M2K's: stated as +-50 ppm, from the TCXO figures and up to
  about 35 ppm of sampling error on synthetic waves. No unit was checked against a reference.
- The logic and scope captures are two different replies, not one instant.
- The host value compared is `--host-value` (default the elevator's DESIGN_ID). The script does not read the host's output.
- The guard limits what **this program** asks for. It cannot stop another program (Scopy) from making a pin an output; after
  one has run, run `check` again before connecting.
- `check` sets all 16 pins to input and reads the setting back. That is the driver's register, not a measurement of the pin.
- libm2k's `M2kAnalogOut.enableChannel(ch, False)` powers the generator channel up despite the argument (read in 0.9.1's
  source), so this program uses `stop()`.
- With the unit's firmware unknown, the library may refuse or misbehave on an old one. Report it; do not update firmware.
- The scope figures are not calibrated against a meter; a 1 kOhm, long-lead tap does not show fast edges truly.
- Trigger, calibration, levels and timing have never run on the instrument.
