# Brief 286 report: registered-boundary variants

Plain headline: registering the ports that carried the worst path raised the timed Fmax by more than 3 % in 20 of 37 paired rows (median +4.9 %) and brought 8 rows that missed their clock to meeting it; 17 rows did not gain. Eight of eleven blocks are done; ipv4_udp_tx, eth_mac_rgmii and sg_dma are not.

## Done
- Pre-registration (PREREG.md, select.py) committed before any Vivado run; the rule names 29 rows in 11 blocks.
- Variants (default unchanged): crc32_step word_reg/byte_reg; arp_responder, mdio_master, igmp_join reg_in; ipv4_udp_rx reg_cfg; fir dsp_bram_reg/dist_ram_reg/serial_reg; dds_awg bram_reg/lut_reg; icmp_echo bram_reg/lutram_reg. Latency declared in ip.yaml; docs/ip_variants.md section 5.
- 37 paired rows measured (Vivado 2026.1, place and route, same parts/clocks/points); numbers in results/286_registered_boundary/README.md and records/.
- Lookup test (flow/tests/test_286_registered_boundary.py): a fixed query picks reg_in for arp_responder (16 entries, 8 ns, Artix-7), orders the crc32_step variants at 3.6 ns, and recommends nothing on the K26 where registering did not help.
- README row, journal line, site changes entry, regenerated VERIFIED records, PR #418.

## How it was verified
Benches (cocotb/Icarus) pass at both settings with latency parameterised; seeded faults caught for each new variant (crc32_step 6/6, arp_responder 8/8, mdio_master 5/5, dds_awg 6/6, fir all but removed ones, igmp_join/ipv4_udp_rx new faults). pytest site/tests 188 passed; flow/tests subset and test_267 pass; doccheck 0 problems.

## What is illustrative
One part per file, one placement per row, assumed quarter-period budget; K26 Fmax at 8 ns is an extrapolation; no board.

## Known gaps
- ipv4_udp_tx, eth_mac_rgmii, sg_dma not done (handshake/skid design not reached).
- The reset port is the next-worst path for mdio_master and arp_responder (K26); not registered. serial_reg still limited by m_ready.
- Two bench defects fixed for all variants (igmp wait window, adv_igmp measured frame end); fir benches cannot offer a sample with c_valid for _reg variants (documented); a hanging fir fault was removed; no formal checks for the new variants; ipc char tool runs under its own 6 GB scope, not 3 GB.
- Library pages on the site were not extended beyond the changes entry.

## Gotchas
fir _reg: s_ready cannot depend on c_valid, so contract differs from base (documented). Registered rows have no before_boundary (test relaxed).

## Course impact
none

## Interview note
Registering a port costs one clock and a flop per bit; it only helps if the next-worst path is not the reset or a handshake. The control against placement noise is the 3 % band.

## Follow-ups
Register rst inside the block as a next variant; skid-buffer variants for udp_tx/eth_mac/sg_dma.
