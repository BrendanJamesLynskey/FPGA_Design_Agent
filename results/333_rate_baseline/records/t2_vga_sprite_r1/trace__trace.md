# Traceability matrix: t2_vga_sprite_r1

Generated 2026-12-22T18:51:03Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `993eec4152b9` (dirty tree); knowledge-bank pin `eaf6794`; 32 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Pixel enable is asserted once every 4 cycles of CLK100MHZ. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
| **REQ-02** Horizontal timing is 800 pixels per line with 640 visible, 16 front porch, 96 sync, 48 back porch. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
| **REQ-03** Vertical timing is 525 lines per frame with 480 visible, 10 front porch, 2 sync, 33 back porch. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
| **REQ-04** VGA_HS is 0 during horizontal sync, 1 otherwise. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
| **REQ-04b** VGA_VS is 0 during vertical sync, 1 otherwise. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
| **REQ-05** No clocking primitive (MMCM or PLL) is instantiated. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-06** A sprite row bit equal to 1 outputs SPRITE_COLOR. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
| **REQ-06b** A sprite row bit equal to 0 outputs BG_COLOR. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
| **REQ-07** ROW0 at offset 0x00 to ROW15 at offset 0x0F are RW with reset 0. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-07a** Bits [31:16] of ROW0 to ROW15 read 0. | - | simulation | vga_sprite_bench.test_registers (tag): pass | pass | - |
| **REQ-07c** Bit 15 of a row is the leftmost pixel. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
| **REQ-07b** A value written to ROWn reads back unchanged in bits [15:0]. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** X at offset 0x10 is RW with reset 0 and a 10-bit field [9:0]. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08b** Y at offset 0x11 is RW with reset 0 and a 10-bit field [9:0]. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08c** Bits [31:10] of X read 0. | - | simulation | vga_sprite_bench.test_registers (tag): pass | pass | - |
| **REQ-08d** Bits [31:10] of Y read 0. | - | simulation | vga_sprite_bench.test_registers (tag): pass | pass | - |
| **REQ-09** SPRITE_COLOR at offset 0x12 is RW, 12-bit RGB 4:4:4 with R in [11:8], reset 4095. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09b** BG_COLOR at offset 0x13 is RW, 12-bit RGB 4:4:4, reset 0. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09c** The 12-bit colour drives VGA_R from bits [11:8], VGA_G from bits [7:4], VGA_B from bits [3:0]. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** CTRL.EN equal to 0 makes every visible pixel BG_COLOR. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
| **REQ-10b** CTRL at offset 0x14 is RW with reset 1, bits [0] EN, [1] BOUNCE, [2] DX_NEG, [3] DY_NEG. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10c** Bits [31:4] of CTRL read 0. | - | simulation | vga_sprite_bench.test_registers (tag): pass | pass | - |
| **REQ-11** With CTRL.BOUNCE equal to 1 X changes by 1 pixel once per frame. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
| **REQ-11b** With CTRL.BOUNCE equal to 1 Y changes by 1 pixel once per frame. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
| **REQ-12** The sprite reverses its horizontal direction when X is 0 or X+16 reaches 640. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
|  |  | formal | vga_sprite_bench.test_bounce_origin_interior (replan formal->simulation): pass | pass |  |
| **REQ-12b** The sprite reverses its vertical direction when Y is 0 or Y+16 reaches 480. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
|  |  | formal | vga_sprite_bench.test_bounce_origin_interior (replan formal->simulation): pass | pass |  |
| **REQ-13** A sprite partly outside the visible area draws only its pixels inside the area. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_sprite_offscreen (tag): pass | pass | - |
| **REQ-14** A sprite fully outside the visible area draws no sprite pixel. | - | simulation | vga_sprite_bench.test_sprite_offscreen (tag): pass | pass | - |
| **REQ-15** VGA_R, VGA_G and VGA_B are 0 outside the 640 x 480 visible area. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_sprite_offscreen (tag): pass | pass | - |
|  |  | formal | vga_sprite_bench.test_frame_chain (replan formal->simulation): pass | pass |  |
| **REQ-16** FRAME increments by 1 per frame at vertical sync start. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass; vga_sprite_bench.test_bounce_origin_interior (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16b** FRAME is a 32-bit read-only register at offset 0x15 with reset 0. | - | simulation | vga_sprite_bench.test_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16d** A write to FRAME is ignored. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16c** Offsets 0x16 to 0x7F read 0. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16e** A write to offsets 0x16 to 0x7F is ignored. | - | simulation | vga_sprite_bench.test_registers (tag): pass; vga_sprite_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** The design ID is SPRT, ASCII 0x53505254. | - | simulation | vga_sprite_bench.test_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The top module is named t2_vga_sprite_top with ports CLK100MHZ, CPU_RESETN, VGA_R, VGA_G, VGA_B, VGA_HS, VGA_VS, as in the master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-18b** The top module has the USB-UART pins named as in the master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-19** CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP are top-level parameters. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-19b** CLKS_PER_BIT is 868. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-19c** TIMEOUT_CYCLES is 100000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-20** The design has no video timing parameters. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-21** CPU_RESETN is active low, asynchronous, asserting at once. | - | simulation | vga_sprite_bench.test_reset_async (tag): pass | pass | - |
|  |  | formal | vga_sprite_bench.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-21b** CPU_RESETN is released synchronised to the rising edge of CLK100MHZ. | - | simulation | vga_sprite_bench.test_reset_async (tag): pass; vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pending | pending |  |
| **REQ-22** In bounce mode a sprite with X >= 624 has X decreasing by 1 per frame. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
|  |  | formal | vga_sprite_bench.test_frame_chain (replan formal->simulation): pass | pass |  |
| **REQ-22b** In bounce mode with X >= 624 and DX_NEG = 0, DX_NEG is set to 1. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
| **REQ-22c** In bounce mode with X >= 624 and DX_NEG = 1, DX_NEG stays 1. | - | simulation | vga_sprite_bench.test_sprite_offscreen (tag): pass | pass | - |
| **REQ-23** In bounce mode a sprite with Y >= 464 has Y decreasing by 1 per frame. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
|  |  | formal | vga_sprite_bench.test_frame_chain (replan formal->simulation): pass | pass |  |
| **REQ-23b** In bounce mode with Y >= 464 and DY_NEG = 0, DY_NEG is set to 1. | - | simulation | vga_sprite_bench.test_frame_chain (tag): pass | pass | - |
| **REQ-23c** In bounce mode with Y >= 464 and DY_NEG = 1, DY_NEG stays 1. | - | simulation | vga_sprite_bench.test_sprite_offscreen (tag): pass | pass | - |

Artefacts: 6 (6 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T18:51:02Z: text changed none; evidence changed none; stale none; added none; removed none.
