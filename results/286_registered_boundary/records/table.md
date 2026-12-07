| Block (part) | Point | Variant | Fmax base / registered (MHz) | Change | Pre-283 Fmax | LUT base / reg | FF base / reg | Latency | Registered worst path | Meets clock |
|---|---|---|---|---|---|---|---|---|---|---|
| arp_responder (Artix-7 xc7a100t-1) | CACHE_N 4 | reg_in | 126.0 / 156.0 | +23.8 % | 151.2 | 514 / 515 | 959 / 1084 | +2 | none | yes -> yes |
| arp_responder (Artix-7 xc7a100t-1) | CACHE_N 16 | reg_in | 120.3 / 137.2 | +14.0 % | 127.3 | 1127 / 1125 | 1939 / 2064 | +2 | none | no -> yes |
| arp_responder (Kria K26 -2LV) | CACHE_N 4 | reg_in | 211.9 / 201.0 | -5.1 % | 288.0 | 514 / 513 | 959 / 1084 | +2 | none | yes -> yes |
| arp_responder (Kria K26 -2LV) | CACHE_N 16 | reg_in | 187.3 / 174.8 | -6.7 % | 227.8 | 1124 / 1123 | 1939 / 2064 | +2 | input | yes -> yes |
| crc32_step (Artix-7 xc7a100t-1) | default | word_reg | 221.0 / 282.9 | +28.0 % | None | 95 / 99 | 33 / 98 | 1 -> 2 | none | no -> yes |
| crc32_step (Artix-7 xc7a100t-1) | default | byte_reg | 253.0 / 298.9 | +18.1 % | 289.9 | 98 / 97 | 92 / 157 | 4 -> 5 | none | yes -> yes |
| dds_awg (Artix-7 xc7a100t-1) | LUT_W 8 | bram_reg | 180.1 / 196.7 | +9.2 % | 183.4 | 133 / 135 | 49 / 88 | 1 -> 2 | none | no -> no |
| dds_awg (Artix-7 xc7a100t-1) | LUT_W 12 | bram_reg | 173.9 / 194.3 | +11.7 % | 186.8 | 137 / 136 | 49 / 88 | 1 -> 2 | none | no -> no |
| dds_awg (Artix-7 xc7a100t-1) | LUT_W 8 | lut_reg | 195.4 / 216.2 | +10.6 % | 203.6 | 171 / 172 | 56 / 95 | 1 -> 2 | none | no -> no |
| dds_awg (Artix-7 xc7a100t-1) | LUT_W 12 | lut_reg | 147.7 / 154.9 | +4.9 % | 148.3 | 871 / 871 | 100 / 139 | 1 -> 2 | none | no -> no |
| fir (Artix-7 xc7a100t-1) | TAPS 64 | dsp_bram_reg | 241.1 / 266.2 | +10.4 % | 272.2 | 287 / 293 | 464 / 492 | 26 -> 27 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 16 | dsp_bram_reg | 241.1 / 255.8 | +6.1 % | 267.1 | 361 / 369 | 563 / 599 | 14 -> 15 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 32 | dsp_bram_reg | 238.8 / 266.3 | +11.5 % | 263.4 | 378 / 388 | 576 / 612 | 18 -> 19 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 64 | dist_ram_reg | 231.7 / 263.5 | +13.7 % | 269.3 | 352 / 355 | 464 / 492 | 26 -> 27 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 16 | dist_ram_reg | 227.2 / 267.7 | +17.8 % | 275.3 | 449 / 457 | 563 / 599 | 14 -> 15 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 32 | dist_ram_reg | 244.2 / 263.7 | +8.0 % | 269.5 | 467 / 474 | 576 / 612 | 18 -> 19 | none | no -> yes |
| fir (Artix-7 xc7a100t-1) | TAPS 64 | serial_reg | 244.2 / 243.4 | -0.3 % | 307.5 | 196 / 196 | 237 / 265 | 72 -> 73 | input | no -> no |
| fir (Artix-7 xc7a100t-1) | TAPS 16 | serial_reg | 243.6 / 240.6 | -1.2 % | 284.3 | 182 / 186 | 269 / 305 | 24 -> 25 | input | no -> no |
| fir (Artix-7 xc7a100t-1) | TAPS 32 | serial_reg | 237.6 / 238.2 | +0.3 % | 292.0 | 192 / 195 | 279 / 315 | 40 -> 41 | input | no -> no |
| icmp_echo (Artix-7 xc7a100t-1) | BUF_BYTES 2048 | bram_reg | 138.2 / 139.6 | +1.0 % | 138.2 | 378 / 379 | 497 / 577 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Artix-7 xc7a100t-1) | BUF_BYTES 16384 | bram_reg | 128.0 / 137.8 | +7.7 % | 138.6 | 382 / 382 | 497 / 577 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Artix-7 xc7a100t-1) | BUF_BYTES 2048 | lutram_reg | 125.7 / 127.8 | +1.7 % | 130.0 | 885 / 888 | 509 / 589 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Artix-7 xc7a100t-1) | BUF_BYTES 16384 | lutram_reg | 109.6 / 102.4 | -6.6 % | 104.0 | 4406 / 4401 | 556 / 635 | 5 -> 5 | none | no -> no |
| icmp_echo (Kria K26 -2LV) | BUF_BYTES 2048 | bram_reg | 236.2 / 277.2 | +17.4 % | 236.1 | 397 / 395 | 497 / 577 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Kria K26 -2LV) | BUF_BYTES 16384 | bram_reg | 228.3 / 249.1 | +9.1 % | 258.5 | 411 / 413 | 497 / 577 | 5 -> 5 | input | yes -> yes |
| icmp_echo (Kria K26 -2LV) | BUF_BYTES 2048 | lutram_reg | 244.7 / 240.7 | -1.6 % | 235.5 | 823 / 823 | 507 / 587 | 5 -> 5 | none | yes -> yes |
| icmp_echo (Kria K26 -2LV) | BUF_BYTES 16384 | lutram_reg | 163.5 / 179.9 | +10.0 % | 163.3 | 3859 / 3861 | 551 / 631 | 5 -> 5 | none | yes -> yes |
| igmp_join (Artix-7 xc7a100t-1) | N_GROUPS 4 | reg_in | 128.3 / 128.3 | +0.0 % | 128.2 | 1010 / 695 | 568 / 502 | +3 | none | yes -> yes |
| igmp_join (Artix-7 xc7a100t-1) | N_GROUPS 8 | reg_in | 127.6 / 125.1 | -2.0 % | 127.7 | 1514 / 1519 | 661 / 1016 | +3 | none | yes -> yes |
| igmp_join (Kria K26 -2LV) | N_GROUPS 4 | reg_in | 228.0 / 246.1 | +7.9 % | 237.7 | 1024 / 1021 | 568 / 791 | +3 | none | yes -> yes |
| igmp_join (Kria K26 -2LV) | N_GROUPS 8 | reg_in | 225.7 / 217.5 | -3.6 % | 232.1 | 1502 / 1502 | 661 / 1016 | +3 | none | yes -> yes |
| ipv4_udp_rx (Artix-7 xc7a100t-1) | N_PORTS 4 | reg_cfg | 132.0 / 130.1 | -1.4 % | 133.6 | 468 / 467 | 573 / 673 | +6 | none | yes -> yes |
| ipv4_udp_rx (Artix-7 xc7a100t-1) | N_PORTS 8 | reg_cfg | 127.3 / 133.4 | +4.8 % | 132.6 | 508 / 508 | 576 / 744 | +6 | none | yes -> yes |
| ipv4_udp_rx (Kria K26 -2LV) | N_PORTS 4 | reg_cfg | 225.4 / 213.1 | -5.5 % | 243.7 | 447 / 447 | 573 / 673 | +6 | input | yes -> yes |
| ipv4_udp_rx (Kria K26 -2LV) | N_PORTS 8 | reg_cfg | 210.5 / 201.7 | -4.2 % | 215.5 | 487 / 486 | 576 / 744 | +6 | input | yes -> yes |
| mdio_master (Artix-7 xc7a100t-1) | DIV 2 | reg_in | 262.9 / 264.6 | +0.6 % | 284.7 | 101 / 104 | 167 / 196 | +2 | input | yes -> yes |
| mdio_master (Artix-7 xc7a100t-1) | DIV 32 | reg_in | 269.8 / 274.2 | +1.6 % | 306.6 | 99 / 98 | 162 / 191 | +2 | input | yes -> yes |
