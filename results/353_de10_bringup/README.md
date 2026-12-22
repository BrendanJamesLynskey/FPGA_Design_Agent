# 353 part A: DE10-Lite programming and bring-up, without a board

No board was used. Everything here was run against a fake programmer and a fake serial port (`flow/tests/de10_fakes.py`): the programmer prints the wording of the tool's own message templates,
and the serial port is a pseudo-terminal answered by the test shell's Python model.

| Seeded fault | What refuses or reports it | Test |
|---|---|---|
| wrong SHA-256 | `check_file`, before the cable is listed | `test_wrong_hash` (two files) |
| `.pof` renamed `.sof` | `parse_sof`: the magic word is `POF` | `test_a_pof_renamed_to_sof`, `test_a_renamed_pof` |
| wrong JTAG ID | `choose_board`, before the programmer starts | `test_wrong_jtag_id` |
| two boards | `choose_board`: two cables | `test_two_boards` |
| exit 0 without a success line | `check_report`: each of its lines is required | `test_a_programmer_that_exits_0_without_its_line` |
| another DESIGN_ID | the `identity` step | `test_another_design_id` |
| silent UART | the `identity` step, with the wiring to check | `test_a_silent_uart` |

The tests were committed before the code. Separately, the file check was run (reading only) over eight `.sof` files that Quartus had built for earlier work: all eight were accepted, the
checksum stored in each was the JTAG usercode its assembler report names, and the eight `.pof` files built with them were refused under the name `.sof`. Those files are not in this repository.

## Records

- [expect.yaml](expect.yaml): the gate-replay prediction, written before the code: no change.
- [gate_replay.txt](gate_replay.txt): the replay, 0 changed verdicts against the baseline. It exits 2 because the evidence of one old run folder, `333a2_p2_bram_rom_r1`, changed after the corpus was made (reported since brief 348).

## Reproduce

The tests need no board, no Quartus and no key; the replay reads the kept run folders on the owner's PC and changes nothing.

```
.venv/bin/python -m pytest -q flow/tests/test_353_program_sof.py flow/tests/test_353_de10_bringup.py agent/tests/test_353_stage9.py
.venv/bin/python -m flow.gate_replay --expect results/353_de10_bringup/expect.yaml
```

## Known gaps and limits

- Not tried on real hardware: the programmer's real output, the JTAG ID read from a device, the udev rule, the wiring, and every step on a board. If the tool words or orders a line differently, a good load is
  reported as not confirmed, never the reverse.
- `BUILD_STAMP` names the sources, not the file that was loaded ([what the board can prove](../../docs/quartus_back_end.md#what-the-board-can-prove)).
- A serial adapter of the same kind on another board that is not in the local boards file cannot be told from a loose one.
- No temperature, voltage or power figure is read or judged on this board.
