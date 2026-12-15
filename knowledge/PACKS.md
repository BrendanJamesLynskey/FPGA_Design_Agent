# Knowledge packs: names and hashes

The knowledge bank lives in the **private** repository `BrendanJamesLynskey/FPGA_Design_Agent_Knowledge`. This
file records only each unit's and section's name, version, size and hash, so a scored run can prove which frozen
skills it loaded. **No pack content is published here.**

- Private repo commit: `eaf6794` (main, 2026-11-26: merges of PRs #93 (brief 175), #94 (190), #95 (189), #97 (194), #98 (196), #96 (185), #99 (197), then the revert #105 of #100; the units and sections below are re-hashed with tools/hash_layers.py), on top of `6185830` (main, 2026-11-25: merges of PRs #101 (brief 205), #102 (brief 206), #104 (brief 207) and #103 (brief 208), and the earlier merges since 5e2eab8; the units and sections below are re-hashed with tools/hash_layers.py), on top of `5e2eab8` (main, merge of PR #87, 2026-11-21, brief 129: IOB register packing skills artix7-iob-register-packing and zynqmp-iob-register-packing; units and sections below re-hashed from this commit, with the 17 b95 board units), on top of `93d158c` (main, merge of PR #69, 2026-11-17, brief 98: board units updated (ZedBoard Vadj 1.8 V owner-confirmed with JP6 removed, KR260 targetable with its measured facts, AUP-ZU3 built, Arty S7 VREF cited)), on top of `5c10d51` (main, merge of PR #67, 2026-11-17, brief 95: board units for the 21-board catalogue, one KB test example updated because `kv260` is now a real board unit), on top of `2338b83` (main, merge of PR #64, 2026-11-15, brief 64B: `axi-error-responses-reach-arm-cores` in `vendor/amba_axi` and `zynq7000-acp-vs-hp-measured-crossover` in `family/zynq7000`, measured on ZedBoard bump; `register-maps-for-software` corrected (posted-write SLVERR is precise for strongly-ordered, lost for device and non-cacheable); claims and two Zynq-7000 family-matrix rows), on top of `0959c27` (main, merge of PR #62, 2026-11-14, brief 70: measured reset polarity and cost skills for Artix-7 and Zynq UltraScale+, the AMD IP reset map in `vendor/amba_axi`, family-matrix reset rows, a VHDL reset wording fix, eight claims; `family/artix7` budget 236,000), on top of `9b284da` (main, merge of PR #61, 2026-11-13, brief 73: `register-maps-for-software` describes the three interface profiles (house, AMD-compatible, strict), one claim), on top of `20d73e8` (main, merge of PR #60, 2026-11-13, brief 69: `amd-axi4-lite-ip-register-behaviour` in `vendor/amba_axi` section `ip-cores`, the measured register and bus-response behaviour of nine AMD AXI4-Lite IPs against the house convention, ten claims; `register-maps-for-software` links it), on top of `aa71844` (main, merge of PR #59, 2026-11-13, brief 64A3: `register-maps-for-software` states the `split` default (SLVERR on reads of a hole, OKAY on writes) and the error-capture registers, one claim), on top of `bd26415` (main, merge of PR #58, 2026-11-13, brief 56A: the `high-speed-serial` section of `family/zynq_ultrascale_plus` (eight GTH skills: basics, clocking and line rates, reset and initialisation, line coding and bonding, loopback/PRBS/eye scan, protocol IPs, 2026.1 licences, design gates), the KR260 SFP+ lane corrected to `GTHE4_CHANNEL_X0Y6`, claims, an I/O family-matrix note and the 2026.1 Basic tier notes), on top of `1fc7ed8` (main, merge of PR #57, 2026-11-13, brief 64A2: `register-maps-for-software` house conventions (OKAY inside a block, DECERR outside, no read side effects, same-clock priority, snapshot groups, datasheets), `zynq-cache-coherency-for-dma` ZU+ HPC minimum set, `custom-instruction-or-accelerator` complete-in-MEM style and the stalled-mispredict pitfall, two claims, an AMBA family-matrix note), on top of `3e9ede5` (main, merge of PR #56, 2026-11-13: one word in `custom-instruction-or-accelerator`, the merged logic is "likely" the operand muxes), on top of `44e6eee` (main, merge of PR #54, 2026-11-13: a family-matrix row for DDR input and output registers per family, outside every hashed unit), on top of `d2ef56e` (main, merge of PR #55, 2026-11-13: the HW/SW interface and partitioning unit `vendor/hw_sw_codesign`, section `hw-sw-codesign`, six skills, two family-matrix rows (PL DMA coherency, PL-to-PS interrupt numbers), four claims), on top of `c6f19ab` (main, merge of PR #52, 2026-11-12: the 7-series delay model for the design-time timing plan, an arithmetic family-matrix row and DSP inference notes, outside every hashed unit), on top of `8d6f300` (main, merge of PR #53, 2026-11-12: `axi-protocol-assertions-and-formal` states the checker-proof result after the review round) and `d5fa30b` (main, merge of PR #51, 2026-11-12: the measured checker-proof pattern and the Vivado 2026.1 Basic build test of five AXI cores; unit `vendor/amba_axi` and its `ip-cores` and `simulation` sections re-hashed), on top of `58ee00d` (main, merge of PR #48, 2026-11-12, brief 49: the family matrix cites 2026.1 guide editions and probe records; the pin check re-run on 2026.1; `amd-axi-infrastructure-ip-and-licences` and `amd-ip-non-project-flow-and-licences` cite the 2026.1 licence query), on top of `edb6a88` (main, merge of PR #50, 2026-11-12: the build-reproducibility unit `vendor/build_reproducibility`, section `build-reproducibility`, three skills, one family-matrix row, four claims), on top of `315c10e` (main, merge of PR #47, 2026-11-12: the assurance and traceability unit `vendor/assurance`, section `assurance-traceability`, five skills, one family-matrix row), on top of `92a6493` (main, merge of PR #49, 2026-11-12: the VHDL units `vendor/vhdl_design`, section `vhdl`, five skills, and `vendor/vhdl_verification`, section `simulation`, three skills), and earlier at `811b840` (main, merge of PR #46, 2026-11-11, brief 48: Vivado 2026.1 re-pin; `amd-ip-non-project-flow-and-licences` states the 2026.1 licence counts and xxv_ethernet 5.1), on top of `cf8408f` (main, 2026-11-11; merges PR #45 (brief 30: hardware-in-the-loop unit `vendor/hil_verification`, section `hardware-in-the-loop`, four skills), and earlier at `283afd9`: PR #44 (brief 24: FSM discipline skill `artix7-fsm-discipline` in `family/artix7`, `fsm-coverage` in `vendor/free_simulators`, budgets 229,000 and 16,000, one family-matrix row), and earlier at `e709554`: PR #42 (brief 36: skill-index vectors under `indexes/`, outside every layer), PR #43 (brief 40: packet-processing unit `vendor/packet_processing`, section `packet-processing`, two family-matrix rows), and earlier at `e3cf892`: PR #41 (brief 20 part B: measured I/O timing, virtual clocks, uncertainty; family-matrix rows), and earlier at `a598197`: PR #40 (index and test fixes), PR #39 (brief 41: fanout/replication skill from the 2014 training cross-check), PR #37 (brief 20 part A: measured multicycle and slow-FSM skill), and earlier at `af81c89`: PR #38 (brief 31: family-difference matrix `family_matrix/`, family notes in 10 skills, new skill `zynqmp-porting-from-7-series`, part-aware selection), PR #36 (brief 21: version claims sidecar and probe), and earlier at `68673cb`: PR #35 (brief 19: four ipgen adapter notes in `vendor/amd_ip_cores`, budget 46,000), PR #34 (AVAL-46 measured in the MMCM skill), and earlier at `ab7fc4c`: PR #33 (brief 17: AMBA and AXI, new unit `vendor/amba_axi`), PR #32 (brief 16: CDC check skill), PR #29 `qr-area1-xpm`, PR #30 `qr-area3-kb` and PR #31 (XPM skill back under the 6,000-byte cap), after the briefs 10 B0, 13 and 13b layers: Zynq-7000, Zynq UltraScale+, ZedBoard, KR260, `vendor/amd_constraints`, `vendor/amd_ip_cores`; earlier: `1e589ea` PR #9 `kb-device-knowhow` brief 04j: device primitives, MMCM/PLL configuration,
  LUT6 fabric design, Vivado synthesis attributes and inference templates, STA report interpretation; earlier: `d6679f5`
  PR #8 `rtl-pack-v3`, generic layer re-pinned to RTL_Knowledge_Pack v3.0; PR #7
  `217c751` brief 04h, the Artix-7 family and device layers; earlier: `16696e6` PR #6 brief 04f, `6db99dd` PR #5 04e,
  `5fa656fb8312` PR #4 04c, `238fec497e24` PR #3 04d, `6a677334d5c4` PR #2 F1A2).
- **Skill-index vectors (brief 36):** `indexes/skill_vectors.npz` sha256 `8cffa6ab47ad2379a8c01dd58f6d33dd08c82c20bbc2be3fa7dd89f674bb9558`,
  `indexes/skill_vectors.json` sha256 `52492523aad97a236648abaf1fa534768e411447f5f6ee44d7de2a12d64b0c26` (222 skills,
  BAAI/bge-small-en-v1.5, 384 dimensions; knowledge PR `b36-skill-routing`, merged with `e3cf892`). Derived data, in no unit's hash;
  `agent/core/skill_index.py` checks each skill's SHA-256 against the manifest and searches a changed skill by BM25 alone.
  Unchanged at `2338b83`: not rebuilt for the skills added since (brief 30's four, the eight VHDL skills, the five
  assurance skills, the three build-reproducibility skills and the six hw-sw-codesign skills), which are therefore searched by BM25 alone until the vectors are rebuilt in the knowledge repo.
- **Know-how maps (brief 318):** `maps/m1_features.yaml` sha256 `cecb22d4238229dadbd90b7f5a9a83d757272ae37803fe8351764baef7a17513` (19 features), `maps/m2_failure_codes.yaml` sha256 `fc3c8496f3fc09c607a2bfb09db230e59cc0b8e77f1f27f540ac593c8c2ced8e` (90 codes, 16 gates); knowledge PR #128, commit `30c1ad5576508fa2ba70760255b838027eed829a`, made by `agent/core/know_how_maps.py` from skill names, text and front matter and this repository's documentation. Derived data, in no unit's hash; not loaded by the flow. Scored in `results/318_know_how_maps`.
- **Vivado version the bank was measured on: 2026.1** (brief 48, 2026-11-11; an earlier release before that, brief 21). The 2026.1 probe and diff are in the private repo's `reports/` and `tools/version_probe/baseline/probe_2026.1.json`; measured numbers marked `manual` in the claims were not re-measured by brief 48. Every version-bound fact (rule severities, command
  options, IP versions, measured numbers, cited guide versions) is indexed with the version it was verified on in the private
  repo's `claims/`; its `docs/VERSION_UPGRADE.md` is the procedure for a new version (probe, diff, review, re-pin here, regression,
  switch). `flow/version_pin.py` holds this version; each build's `gates.json` carries `vivado_version`, `kb_measured_version` and
  `kb_version_match`. Re-pinning for a new version updates this line, the hashes below and `KB_MEASURED_VERSION`.
- Generic source: the private repository `BrendanJamesLynskey/RTL_Knowledge_Pack`, annotated tag `v3.0`, commit
  `b2ae875e0d7572fc16ff80a4576cac4de4b92efd` (33 skills; v3 adds five vendor-neutral RTL implementation skills from
  AMD UG949 chapter 3 and no sections). `v2.2` (`6f99fbdae4409e4f740ee17a61e4cdf797ac405f`, 28 skills) is superseded;
  its skill files are byte-identical to `v2.1`. `techniques/` and `functions/` are that tag converted to Agent Skills by
  `tools/import_rtl_pack.py` in the knowledge repo (bodies byte-identical; a test re-imports and compares).
- AMD Ross: https://github.com/Xilinx/ross-ai-assistant, commit `dce0fb90611b144dd529490359b51cea5d0d5596`
  (release 2026.10.1, MIT, Copyright (C) 2026 Advanced Micro Devices, Inc.).
- Format: Agent Skills, filed by section: `<unit>/<section>/<skill>/SKILL.md` with YAML front matter `name`,
  `description`, `axis`, `section` and optional `also`; an `INDEX.md` and `MANIFEST.sha256` per section; a
  `PROVENANCE.md` and `MANIFEST.sha256` per unit; a root `SECTIONS.yaml` (the vocabulary) and root `INDEX.md`.
- **Hash** of a unit or a section = SHA-256 of its `MANIFEST.sha256` (`sha256sum <dir>/MANIFEST.sha256`
  reproduces it; `python3 tools/hash_layers.py` in the private repo re-checks every file). **Bundle `generic`** =
  `sha256sum techniques/MANIFEST.sha256 functions/MANIFEST.sha256 | sha256sum`.
- **Skill bytes** = every `SKILL.md` of the unit, front matter included (what an arm that preloads it reads); every
  sectioned `SKILL.md` and `INDEX.md` is at most 6,000 bytes. Index bytes are listed beside the budget, not in it
  (since 04d; see below). Tokens are approximated as characters / 4. Raw AMD PDFs are never committed to either
  repository.

## By axis

The axes are: techniques and functions (together the `generic` bundle), vendor, family, board, and procedures.

| Unit | Name | Version | Skills | Files | Skill bytes (budget) | Index bytes | ~Tokens | Hash |
|---|---|---|---|---|---|---|---|---|
| `techniques/` | generic: techniques | RTL_Knowledge_Pack `v3.0` @ `b2ae875` (2026-11-02) | 22 | 40 | 92,982 (none) | 8,287 | 23,246 | `06b70442fffde7835151888e3ff1a9e8f2b0c1f44f6abe4d8591731d2688e054` |
| `functions/` | generic: functional areas | RTL_Knowledge_Pack `v3.0` @ `b2ae875` (2026-11-02) | 11 | 20 | 45,956 (none) | 3,826 | 11,489 | `daea2321a397f7e4dfcdca2f5741c8f421854ebe0e85ddfd6a5485309b21a540` |
| **bundle `generic`** | techniques + functions | `v3.0` | 33 | - | 138,938 (<= 152,000; was 116,872 <= 120,000 at v2.2) | 12,113 | 34,735 | `917c809dc1ba02a6408c6924ffbc5f61ec272eeb49b47d6ef626780efcdfcb5a` |
| `vendor/ross_distilled/` | vendor: Ross distilled | 1 (2026-10-30; sectioned 2026-10-31) | 16 | 26 | 66,807 (<= 67,000) | 5,000 | 16,702 | `06794c3a7ec8f4c286b8d8044c348b440ca6ce9d7b1f4997138dac4d5107723c` |
| `vendor/free_simulators/` | vendor: free-simulator capabilities and cocotb_coverage usage (ours, from the owner's matrix and the cocotb-coverage 2.0 source) | 3 (2026-11-11, 24: fsm-coverage) | 4 | 6 | 14,449 (<= 16,000) | 1,183 | 3,612 | `eb33c59d3f68448098d06c215c7afa886377e335a8a3435d3e1c8f299df7e803` |
| `vendor/vivado_synthesis/` | vendor: Vivado synthesis attributes and inference templates (ours, from UG901/UG912/UG949) | 1 (2026-11-03, 04j) | 5 | 8 | 26,625 (<= 28,000) | 2,109 | 6,656 | `728927404fbe9a1e655ef377803c48ec7bb271e7833b900449bfba589460ffc0` |
| `vendor/ross_shipped/` | vendor: Ross as shipped | Ross release 2026.10.1 | 50 | 1,195 | 918,458 (none) | 12,578 | 225,565 | `3d2cf1b50012d4676a3b432f0725b00848795059224f913935e37cc98846e773` |
| `family/artix7/` | family: Artix-7 technology (04h added 4; 04j added 10: primitives catalogue, clocking configuration, LUT6 fabric) | 6 (2026-11-14, 70: measured reset polarity and cost) | 47 | 62 | 241,185 (<= 242,000) | 17,479 | 60,296 | `b21bad7e844d4f7ac7ba3db425a3b4fe9d8399de873f3b9c35a4d3e809b97186` |
| `device/xc7a100tcsg324-1/` | device: the part on the Nexys A7-100T (xc7a100tcsg324-1) | 2 (2026-11-03, 04j: +1 primitives) | 5 | 11 | 16,295 (<= 18,000) | 2,992 | 4,074 | `a92427e0c7a38d2a6c4409c265cfdf19b5fbc37636d53234bac16e5d5b7ffad7` |
| `board/nexys_a7_100t/` | board: Digilent Nexys A7-100T | 2 (2026-10-31, 04c: v2) | 13 | 24 | 39,073 (<= 45,000) | 5,036 | 9,768 | `15c781ea57ce3c45ef22b945aac180d0a01b525c5d9c1432f6a06503a8baaccf` |
| `procedures/` | procedures: board onboarding; UltraFast stages; verification stages | 5 (2026-11-04: the V2 skill names the `V_*` checker macros) | 15 | 19 | 58,749 (<= 72,000) | 4,048 | 14,687 | `7f1d3c10d7b25589ea75b99e15f036d3ad0b528bc9f26ef415358f53efb1fa80` |
| `vendor/amd_constraints/` | vendor: AMD constraints (ours; clocks, I/O delays, exceptions; brief 13b) | 1 (2026-11-10, 13b) | 10 | 12 | 53,387 (<= 56,000) | 4,319 | 13,347 | `6976ed19a2860b5bd02d6d877c8245d1e07cbcb8f103288f078bb4137c53d8c9` |
| `vendor/amd_ip_cores/` | vendor: free AMD IP cores (ours; FIR, DDS, FFT, memory, DSP; brief 13; brief 19: four ipgen adapter notes) | 2 (2026-11-10, 19) | 10 | 12 | 44,128 (<= 46,000) | 3,733 | 11,032 | `7407c134ed4bb38512fd703725da45ffa3dfea2a40cb978b1abf579220df5645` |
| `vendor/amba_axi/` | vendor: AMBA AXI4, AXI4-Lite, AXI4-Stream, APB/AHB rules, AMD AXI IP and verification (ours; brief 17) | 5 (2026-11-15, 64B: measured on ZedBoard) | 18 | 22 | 76,336 (<= 80,000) | 6,556 | 19,084 | `5e01394f61fbfd01709f899b92b6fc2e3722a3000f1d23c39efe488fa1b25a41` |
| `vendor/packet_processing/` | vendor: packet processing (ours; MAC framing and FCS, parsing, match-action, rewrite, queues, switching; brief 40) | 1 (2026-11-11, 40) | 5 | 7 | 22,443 (<= 30,000) | 2,269 | 5,611 | `4afa4971a260d82246cedc8f23b6200604703f3a3b505bbab722f091b94985a5` |
| `vendor/hil_verification/` | vendor: hardware-in-the-loop verification (ours; on-board instruments, instrument drivers, measured-against-model checks; brief 30) | 1 (2026-11-11, 30) | 4 | 6 | 14,502 (<= 30,000) | 1,787 | 3,626 | `6fcc7e9eef5884c06ffdda7e813babccaa237c4f2ff0809f211b0e317f6bc7ff` |
| `vendor/vhdl_design/` | vendor: VHDL-2008 design in the vendor flow (ours; the subset Vivado 2026.1 accepts, types and drivers, processes, resets and FSMs, records and generics, mixed-language boundary; brief 55) | 2 (2026-11-14, 70: measured reset polarity and cost) | 5 | 7 | 25,498 (<= 30,000) | 2,162 | 6,374 | `920badcccb170d4518069090a5764a18ae6cad4b0c3cfbe09780716c6677147e` |
| `vendor/vhdl_verification/` | vendor: VHDL verification (ours; GHDL and xsim, VUnit/OSVVM/UVVM, cocotb, PSL and formal; brief 55) | 1 (2026-11-12, 55) | 3 | 5 | 12,576 (<= 20,000) | 1,304 | 3,144 | `ac5f405eb2afac2f394395098e5285f6a52209d02385f7b1ce8d21eafa6221cd` |
| `vendor/assurance/` | vendor: assurance and traceability (ours; requirement quality and methods, coverage justification, independence and change control, tool assessment, assurance levels; brief 53) | 1 (2026-11-12, 53) | 5 | 7 | 21,795 (<= 30,000) | 2,427 | 5,449 | `1e9e43f7e74f1c111b707d77e1cd3accaed70ad15cff72bc3f24e34f3122e36c` |
| `vendor/build_reproducibility/` | vendor: reproducible builds and build identity (ours; non-determinism sources and how to pin and record them, a build ID in USR_ACCESS read back over JTAG, release bundles; brief 54) | 1 (2026-11-12, 54) | 3 | 5 | 11,774 (<= 24,000) | 1,508 | 2,944 | `07225b0d81c260566bcbff707b420f655881c7e27cbf2fac550649de5b709e7c` |
| `vendor/hw_sw_codesign/` | vendor: HW/SW interface and partitioning (ours; profiling and the cost model, custom instruction against accelerator against software, register maps, AXI-Stream with DMA, descriptor rings, interrupts, cache coherency on the Zynq PS ports, Linux UIO and device-tree overlays; brief 64) | 2 (2026-11-15, 64B: measured on ZedBoard) | 6 | 8 | 35,332 (<= 36,000) | 2,873 | 8,833 | `79932702f7f17cc6aeeb87cbd5ce173ba98fad87c2eb12459894ec118493dcfb` |
| `family/zynq7000/` | family: Zynq-7000 PS7 basics (ours, from UG585/UG470) | 2 (2026-11-15, 64B: measured on ZedBoard) | 9 | 15 | 27,333 (none) | 2,771 | 6,833 | `44052dbac298edd0ac9b5ee8d3a029dac93001cc9d17ef2e65b049ad81c69200` |
| `family/zynq_ultrascale_plus/` | family: Zynq UltraScale+ (PS8, GTH, K26 SOM; ours) | 4 (2026-11-14, 70: measured reset polarity and cost) | 26 | 36 | 108,053 (none) | 8,752 | 27,013 | `c55991540b377c206eddd8a6eb59d96d2f88ea6316f1d6892ffc5773a74e96d6` |
| `device/xc7z020clg484-1/` | device: the Zynq-7020 part on the ZedBoard (xc7z020clg484-1) | 1 (2026-11-09, 10 B0) | 3 | 7 | 7,062 (none) | 1,153 | 1,766 | `541c7bbd3add40d205c65840f038d96e17b023b061fa4c65a1887658e9488a6f` |
| `device/xck26/` | device: the K26 SOM part (xck26-sfvc784-2LV-c) | 1 (2026-11-09, 10 B0) | 3 | 7 | 6,497 (none) | 1,149 | 1,624 | `111bbb00559b7f8add60d3721c7c838085b5564b7e58bd713115567c913dd354` |
| `board/kr260/` | board: AMD Kria KR260 | 2 (2026-11-13, 56A: SFP+ lane site) | 12 | 23 | 30,788 (none) | 3,704 | 7,697 | `3b492a72eea922903eb6b30187fb806d7fbbabf25af87803c72b30175ada4abc` |
| `board/zedboard/` | board: Avnet/Digilent ZedBoard | 1 (2026-11-09, 10 B0) | 15 | 28 | 37,036 (none) | 4,634 | 9,259 | `1d00393949d8c3b90226232405c4036e2e2fabc4b5d569eb2d0d03877d902305` |
| `board/adalm_pluto/` | board: adalm_pluto | 1 (2026-11-20, b95) | 1 | 3 | 3,033 (none) | 446 | 758 | `7b35d5bce6a299dac968810b5ba4973220ee5221af93cef937c713b92cf58f47` |
| `board/arty_a7_100t/` | board: arty_a7_100t | 1 (2026-11-20, b95) | 1 | 3 | 3,039 (none) | 433 | 760 | `b2d4e5df0ba454bcb43f78a1b45dfb7df9d5b22ff31af8c28782253e5e47117b` |
| `board/arty_a7_35t/` | board: arty_a7_35t | 1 (2026-11-20, b95) | 1 | 3 | 3,056 (none) | 431 | 764 | `37832b065b9d8776c3bf18fac3ad497aeaac500fa7f45a4baf15f4b4e73a59e3` |
| `board/arty_s7_50/` | board: arty_s7_50 | 1 (2026-11-20, b95) | 1 | 3 | 3,346 (none) | 426 | 836 | `0e2f8ac27b1d892a57aeed0b2428a91b476f39acdc8a5cc94fdd200a238e86e5` |
| `board/aup_zu3/` | board: aup_zu3 | 1 (2026-11-20, b95) | 1 | 3 | 5,738 (none) | 425 | 1,434 | `adbf22915e6814c74a7422b7711932aaa7316a46a672e0662824217262843717` |
| `board/basys3/` | board: basys3 | 1 (2026-11-20, b95) | 1 | 3 | 3,456 (none) | 415 | 864 | `a5b961addd45c40d57852a6193755b5cf74938c7581458fc69803b75b1bd5326` |
| `board/cmod_a7_35t/` | board: cmod_a7_35t | 1 (2026-11-20, b95) | 1 | 3 | 3,048 (none) | 429 | 762 | `54f69a34f241f57162e3b186b0efbdf6cce4f9fffff5b346a168fcaff7989b76` |
| `board/cora_z7_07s/` | board: cora_z7_07s | 1 (2026-11-20, b95) | 1 | 3 | 2,950 (none) | 430 | 738 | `8f3a23af92d0eb73ce09ec746eb3fad3498cfb5af599b09ee9a0dc940d9ec028` |
| `board/cora_z7_10/` | board: cora_z7_10 | 1 (2026-11-20, b95) | 1 | 3 | 2,938 (none) | 426 | 734 | `b37709b300129f0ab92221746b4cbb69179e6556692f1474e9ff13c4b1a698f4` |
| `board/genesys2/` | board: genesys2 | 1 (2026-11-20, b95) | 1 | 3 | 3,053 (none) | 422 | 763 | `019efc287bf849526b7031a8082b9377ebc26ffc044ccb07c5e7040e5d654f41` |
| `board/kv260/` | board: kv260 | 1 (2026-11-20, b95) | 1 | 3 | 3,398 (none) | 437 | 850 | `8f31b2905ac68e3b2acea0195dd84046b2100246680d2504441c28afb16121d0` |
| `board/nexys_video/` | board: nexys_video | 1 (2026-11-20, b95) | 1 | 3 | 3,414 (none) | 430 | 854 | `37e475c0cbd39a52327115c0c13445fc991ad2b572c144d95a09df01440ce779` |
| `board/pynq_z2/` | board: pynq_z2 | 1 (2026-11-20, b95) | 1 | 3 | 3,192 (none) | 412 | 798 | `937946363361d8dc007d4b074ef78d427540c88d8f2e7b083c107ccb2bb7bcc7` |
| `board/ultra96_v2/` | board: ultra96_v2 | 1 (2026-11-20, b95) | 1 | 3 | 2,798 (none) | 427 | 700 | `34aa56e03daf8b70b8423013f404882920a555ea449b7122c8a6d7e630ef1d91` |
| `board/zcu104/` | board: zcu104 | 1 (2026-11-20, b95) | 1 | 3 | 3,111 (none) | 414 | 778 | `ea2b3db2ce55738e6bbb9a363a6edec3853d243b381f938ee1b23b79d3acc587` |
| `board/zybo_z7_10/` | board: zybo_z7_10 | 1 (2026-11-20, b95) | 1 | 3 | 3,056 (none) | 426 | 764 | `715e783d4c9caeaed2bf23db85d5cbb68eb82f98f3fb803a5f070769c1e3722c` |
| `board/zybo_z7_20/` | board: zybo_z7_20 | 1 (2026-11-20, b95) | 1 | 3 | 2,967 (none) | 426 | 742 | `1d873b7326af484f8baa3d4e6872c5a4495586a32dd7dc4b6884c855ef34dfa7` |
| `library/` | library (search_docs corpus: 1,783 chunks) | 2 (2026-11-02, 04h: +15 chunks) | 0 | 16 | 0 (none) | 0 | 0 | `04ede99be370ae925d7596cc4a63af9c1a136500de661f6acfb8dfdf35c228d6` |

Root files: `SECTIONS.yaml` sha256 `98a853be4b563073b3dab72ac1aacb39c3478bb4d3bf6705db3a429c12c9b1d4`; `INDEX.md` sha256
`17cff132257e59e9c7317560b5b6c45975ab0987446af658176d79b8626a4b08`.

## The vocabulary

`SECTIONS.yaml` defines 68 section ids: 19 techniques and 21 functional areas (generic; their ids,
kinds and definitions come from RTL_Knowledge_Pack `v3.0` and must match it), 4 device (04j added `primitives`), 21 tool-flow (vendor topics; 04j added `synthesis-attributes`, brief 13 `ip-cores`, brief 17 `amba`, brief 40 `packet-processing`, brief 30 `hardware-in-the-loop`, brief 55 `vhdl`, brief 53 `assurance-traceability`, brief 54 `build-reproducibility`, brief 64 `hw-sw-codesign`) and
3 procedures (`board-onboarding`, `ultrafast`, `verification-stages`). One id means one thing on every axis. Sections with no skill yet (gaps; this list is as of 2026-11-03 and is not re-derived here: the bank's root `INDEX.md` marks the current gaps with "(none yet)"):

- generic (15): `low-power`, `synthesis-and-dft`, `ethernet`, `high-speed-serial`, `usb`, `user-io`, `processors`, `dram`, `flash`, `sd-card`, `audio`, `sensors`, `analog`, `expansion-io`, `power-config` (`clocking` and `timing-concepts` were filled by v3.0).
- `vendor/ross_distilled` (4): `hls`, `vitis-ai`, `segmented-config`, `embedded-software`.
- `family/artix7` (6): `reset`, `arithmetic`, `fifo`, `cdc`, `low-power`, `high-speed-serial` (04h filled `analog`, `dram`, `power-config`).
- `device/xc7a100tcsg324-1` (7; `primitives` added by 04j is filled): `clocking`, `timing-concepts`, `on-chip-memory`, `high-speed-serial`, `dsp`, `dram`, `power-config`.
- `board/nexys_a7_100t` (7): `reset`, `video`, `processors`, `dram`, `analog`, `expansion-io`, `io-standards` (04c filled `ethernet`, `usb`, `flash`, `sd-card`, `audio`, `sensors`).
- `procedures`: none (04c added `board-onboarding`, 04e `ultrafast`, 04f `verification-stages`).

## By section

| Unit | Section | Kind | Skills | Skill bytes | Hash |
|---|---|---|---|---|---|
| `board/adalm_pluto/` | `clocking` | technique | 1 | 3,033 | `149b50ec5c3de4ce2d0c4552823c0d602872ceeb2acd7fb48e6962bca4bf0c3e` |
| `board/arty_a7_100t/` | `clocking` | technique | 1 | 3,039 | `6c91d468b41f6cc95e1534fc5107f4abf7d7d136b29e7259a78f7ba0be28aaf1` |
| `board/arty_a7_35t/` | `clocking` | technique | 1 | 3,056 | `b3420a80dbcbad491a036db82a6df913f1b2dbd4c886f88b7154f9ca5582ee5a` |
| `board/arty_s7_50/` | `clocking` | technique | 1 | 3,346 | `bae5084b1c54fa0c78ba3b58366ef743e41655f86b3b0401c1cd03c6ce16c42e` |
| `board/aup_zu3/` | `clocking` | technique | 1 | 5,738 | `700baf2b61991b36517cea83b44db3bd1c8ad7a99c11abb87cf069a2f62c0ce9` |
| `board/basys3/` | `clocking` | technique | 1 | 3,456 | `7b274e999e2c40df04b1b945df164b3f41905376b39304c6a42a795d168f8d88` |
| `board/cmod_a7_35t/` | `clocking` | technique | 1 | 3,048 | `b9a1b0b536d71bb6181f0ab50ea5b17211556067037b06a67688721f148f99f3` |
| `board/cora_z7_07s/` | `clocking` | technique | 1 | 2,950 | `5bba2a23a6d9f686129a19805959002c1e90ec53add7d07c5910e594aa714e08` |
| `board/cora_z7_10/` | `clocking` | technique | 1 | 2,938 | `e50f42b0ef8fc6c98655c9b88e415fc5bca500c649d3fc794d2204f4c629a99c` |
| `board/genesys2/` | `clocking` | technique | 1 | 3,053 | `7f0f56606de323156ab03cef561972183988906937f7479eb221c1063354c93b` |
| `board/kr260/` | `clocking` | technique | 1 | 3,399 | `29d145181d1fab75d8704aeb31febe424385d99bb0083784fd26a6f1d0564d81` |
| `board/kr260/` | `dram` | function | 1 | 1,781 | `1a670fc749958b6f595501b93dbfe3f5fd4523e2f3802e5f2d82331e57a46153` |
| `board/kr260/` | `ethernet` | function | 2 | 9,053 | `13c1e4230cf7c282ba692e5303cc52959084b4b5513ca48633fb2c10b91fa9c4` |
| `board/kr260/` | `expansion-io` | function | 1 | 2,303 | `e632cd7209e8ca892e620453f54f96f22804c2907f952a3de8b145d7f1190acf` |
| `board/kr260/` | `flash` | function | 1 | 1,556 | `430aaea671b0710fead1081af84cbb9ce0351123f48a0b89e2c5bac48757b0c5` |
| `board/kr260/` | `power-config` | function | 2 | 5,562 | `80f12506cfcd89794a8cb4b597ff239e67f1d21fca164aae3f5c8fbb4ef6ea71` |
| `board/kr260/` | `sd-card` | function | 1 | 1,498 | `10ce75854459b3f632ba3dd7e722c0f09c288e689816b2f45034a723db1c1d82` |
| `board/kr260/` | `usb` | function | 1 | 1,614 | `8da2e063e16039a4087ae57ba49e0a79cd1fac15deb7089d7d62889450c3de9c` |
| `board/kr260/` | `user-io` | function | 1 | 1,917 | `e79adbd27f26bdcb9b7a6484afd7e6b95b76106acc40855e6cc4e7ab288cf363` |
| `board/kr260/` | `video` | function | 1 | 2,105 | `8740c57bf24351a2bc09d8281d92bc446aebe2c3b9220b29187ffb332751ec8a` |
| `board/kv260/` | `clocking` | technique | 1 | 3,398 | `0bf9f28bd09353e0811f3abdf4c7f990639cff7c9f6ba70fd1b2855dc23a5dad` |
| `board/nexys_a7_100t/` | `audio` | function | 2 | 4,684 | `04611adfe9cfacef48c52da63f781a321ecb7640d1e955a952efe8938ae52f7f` |
| `board/nexys_a7_100t/` | `clocking` | technique | 1 | 3,678 | `cdfc9164dab9e6d708af0f9e3b53d6f2e430b7588c95840d28ac879eba0a9e48` |
| `board/nexys_a7_100t/` | `ethernet` | function | 1 | 2,810 | `4d43a9efead8ce3cc2140fec81e31c97d2abc51d1290be81a03f14331e00df25` |
| `board/nexys_a7_100t/` | `flash` | function | 1 | 2,991 | `1246a646d92a41c079b0818c0b3e883ff131b89aa8c06992ba20c266d513ef4e` |
| `board/nexys_a7_100t/` | `power-config` | function | 1 | 4,395 | `0082d947bd859ef7b79e006cd63cd0e84b2fa53c85cc47bb43e42d370e5c131c` |
| `board/nexys_a7_100t/` | `sd-card` | function | 1 | 2,168 | `10d803cee86a9c6331e5abad26eab8882615868e245eb7ef83ce3d66453631a8` |
| `board/nexys_a7_100t/` | `sensors` | function | 2 | 4,899 | `859e60e28ade9ae7818981d8038f7729ad831877aea9cd8d5b0947aea747e373` |
| `board/nexys_a7_100t/` | `serial-buses` | function | 1 | 3,141 | `634d673ecf3dc3eb474ac76736d77a226e292471316bed1b08454521386855a0` |
| `board/nexys_a7_100t/` | `usb` | function | 1 | 2,616 | `08904a4de332fa07dfcda408b6193db43174f55f30b599a3250001576a168bc3` |
| `board/nexys_a7_100t/` | `user-io` | function | 2 | 7,691 | `d032b38fc6d90706c471346a56f44039cac5afa2c12623045a6ee2431e5dd6b9` |
| `board/nexys_video/` | `clocking` | technique | 1 | 3,414 | `d5e4536740d1d597d309519dc825dd90135afbedc4e5571f63d919eae2ba3128` |
| `board/pynq_z2/` | `clocking` | technique | 1 | 3,192 | `71c58204c47924eee64c9fb3dceef0f88f8c7e5f24e1fddfb699869bd402e1bc` |
| `board/ultra96_v2/` | `clocking` | technique | 1 | 2,798 | `dd41ee5946f47fd72b4afc28c3adf1ce2a2a0fff6b044e5bfe68eae1688e9ed9` |
| `board/zcu104/` | `clocking` | technique | 1 | 3,111 | `062346652ac822bfbb68bcb820083324560d049340b55dba534d5e195a44293c` |
| `board/zedboard/` | `audio` | function | 1 | 2,350 | `0b084ff8d460695e796aa4f9261c79a6c3e5880538ef418322876f5a52dc988d` |
| `board/zedboard/` | `clocking` | technique | 1 | 2,635 | `8ccbc7eed95a273eeace5132089cbf074f2dc1273ef0cd0f3ebd09ced2bdaacd` |
| `board/zedboard/` | `dram` | function | 1 | 2,479 | `08a8de9f6a0ac178576625faf4d9b1be9f7ae6457ea7782148e7baec596a27bb` |
| `board/zedboard/` | `ethernet` | function | 1 | 2,002 | `fd32d2d4120b9beed7f4c51d8bd48d30cdb5b413c84f72aee32bb9550d6b2ce7` |
| `board/zedboard/` | `expansion-io` | function | 2 | 4,895 | `faca826cec8d7d3711fea04439cd3c46b92a4dc31511e5ee7bde4705de820fc3` |
| `board/zedboard/` | `flash` | function | 1 | 2,385 | `d2bc33e3d36bf2675def22f81e64f0293acf9640a6f06ac46778f8541d776fda` |
| `board/zedboard/` | `power-config` | function | 1 | 3,846 | `f9345bdf6e939b1120bd393103ea4a059883fca1cdececb24fe54f688663f26b` |
| `board/zedboard/` | `sd-card` | function | 1 | 2,144 | `7964f0d64f15967eb6670fd72bfb4d600e8d50249ee3f04a100baa01a15fbb2f` |
| `board/zedboard/` | `serial-buses` | function | 1 | 2,000 | `0c2dd785e227545af9001d8852a7f03a2db4ebfd62bee31b73edc5b0cfd5db92` |
| `board/zedboard/` | `usb` | function | 1 | 2,370 | `c098b803f7bb8c48661a3f0e1e3c78aaa4fc0ae7ca3ded69dafcf4780bb3b593` |
| `board/zedboard/` | `user-io` | function | 2 | 5,234 | `ac13182f673178860a1aa74cb2f9fe4120f39fddfa6a3bd73d75ca8874593f12` |
| `board/zedboard/` | `video` | function | 2 | 4,696 | `ec1f5f505f7fd45a5bc0511b78da02d377924aeb5430cdef38a52d00412fd6ca` |
| `board/zybo_z7_10/` | `clocking` | technique | 1 | 3,056 | `6cd1f8acdd87312b63855e2ea0c6bb1b3ef74ec1988cd9b156af5ddc9b26cb45` |
| `board/zybo_z7_20/` | `clocking` | technique | 1 | 2,967 | `05317575cea8207a51cc5404c416d8833d1cac42d76dffec5d71c15ee031e418` |
| `device/xc7a100tcsg324-1/` | `analog` | function | 1 | 3,025 | `1e1fc1efc184db3a695597cf54135da60fbcf1ee33de981eb7c4ad1460f8e704` |
| `device/xc7a100tcsg324-1/` | `io-standards` | device | 1 | 3,438 | `caff21b59a60ba8561dedeedd8bf610479d8b20a35c2a6ece89ff4e3adf32d6f` |
| `device/xc7a100tcsg324-1/` | `logic-fabric` | device | 1 | 2,981 | `dd3e1d0913e54847ef47313f30d5ccb51fae16e7030d106637a1c6cdec835a47` |
| `device/xc7a100tcsg324-1/` | `pin-planning` | device | 1 | 3,300 | `5732913f63c198e5a0e456b5b357111c073c32e6ef16739855beb5866803be54` |
| `device/xc7a100tcsg324-1/` | `primitives` | device | 1 | 3,551 | `ce246609ebe86412a7514481a58b45b6098c505e54b5d788fd3f4af1ff327784` |
| `device/xc7z020clg484-1/` | `analog` | function | 1 | 1,983 | `9204c4bf099d0a49a1db6667ea9b44e65b65d48d5f5b7f35b53915760f75cf48` |
| `device/xc7z020clg484-1/` | `io-standards` | device | 1 | 2,512 | `53279a3cabed434b4e5a24ddf8112deca29bbaeb7f05a7cd84b59033cadfd2ac` |
| `device/xc7z020clg484-1/` | `logic-fabric` | device | 1 | 2,567 | `dca07d5e8d3c11aecf9823f442e05377ebeb0d72bb7e197ca4dc5db7a2eb7242` |
| `device/xck26/` | `io-standards` | device | 1 | 2,764 | `8cbaf1b91b3c140ffb492277f0f10a6ee10791d5e1b0393667782a10100c8a4e` |
| `device/xck26/` | `logic-fabric` | device | 1 | 2,182 | `5c814ecdc1cf2f85e39b21ec79f2f8ff032366cacfba991f0e20b17291720845` |
| `device/xck26/` | `primitives` | device | 1 | 1,551 | `4281b5885850e9dcca9d8b4c729722d68c2def432de5f6c9bd1482a4abff2724` |
| `family/artix7/` | `analog` | function | 1 | 4,513 | `67821cec9f1c40a7b5f1adcb5bb9d473f821789a5202c0e1d2e5c1c0332f9680` |
| `family/artix7/` | `cdc` | technique | 6 | 33,651 | `998c3c15278a5ec564840ea9e5e1a321c5af912405ebe234642617b5c06790e9` |
| `family/artix7/` | `clocking` | technique | 5 | 27,445 | `d0cb86bd4380953a69cacfcf157645ee835a323b58ad5ce91f3f9ec38721b5e3` |
| `family/artix7/` | `dram` | function | 1 | 3,661 | `24cb37aa9fd9f7eb1e02b77ab24f121770abdeacb5d04a360b5b4344dfd1cef1` |
| `family/artix7/` | `dsp` | function | 3 | 15,993 | `be996296cd934a9ae12a46cd1a9d84f9354b2e0c37ff6a8c1f20b9dc3d3cd89f` |
| `family/artix7/` | `fsm` | technique | 4 | 22,710 | `f7ef5ed659ba17e35ca7b492e7526a5c5d15c626269f52622cfc35a84030c3e0` |
| `family/artix7/` | `io-standards` | device | 4 | 20,499 | `fc8837ccf2450724bab2ae508b536b2e0fa545dc1e060abde839d7e1eeb18c89` |
| `family/artix7/` | `logic-fabric` | device | 4 | 19,642 | `31ee9a6ed2ec35379e0c1e4e06ec9c38642429fd55f0be49526b2dcb74a89fd6` |
| `family/artix7/` | `on-chip-memory` | function | 2 | 9,437 | `3def687be06300a50b4ae01830e6bc5effd1bf55415768c93fc42d2ed2d127ab` |
| `family/artix7/` | `pin-planning` | device | 5 | 25,643 | `8f24a38122f15ed4abd45ec56b3f6173ef00f4016eace43ed5f7abfe96fc9a24` |
| `family/artix7/` | `power-config` | function | 2 | 8,595 | `dc1004cf4a70e20234b4b0278c1c244952045af9749ead7f6ab76ed98780f0be` |
| `family/artix7/` | `primitives` | device | 6 | 28,882 | `973db3a1cde48f595f0c1afce9d37229d87a2d2d2fa949526101730c3ba4830b` |
| `family/artix7/` | `reset` | technique | 3 | 17,092 | `b528e969bb904725e58be4a71fce85be667d227a4ae1ca396392ef6719d9a97c` |
| `family/artix7/` | `timing-concepts` | technique | 1 | 3,422 | `566f1f9f5374de1c8339c65d8044c6c04c6ab44a2a925bbe0808f5dd487f0105` |
| `family/zynq7000/` | `clocking` | technique | 1 | 2,792 | `5c912bd3b6b5a58b1498b9c8080e41809b9feb7b374ea9ecb9dbb23494f99d12` |
| `family/zynq7000/` | `dram` | function | 3 | 10,399 | `63b267b9aa34d4faf541e8606f902a1cbe62704595a33a754e8019e29dbd3492` |
| `family/zynq7000/` | `io-standards` | device | 1 | 2,360 | `21c40f7d09d06e4e75ca094e5d29b1b5c0287ff060b66c7d5c78c643db98d546` |
| `family/zynq7000/` | `power-config` | function | 3 | 9,000 | `d7fb1f4d2f7fba199ec3c9d506d75e1e713af0b2df83debcc3f8160f4886d070` |
| `family/zynq7000/` | `reset` | technique | 1 | 2,782 | `73463a1e7941f304a34f349f2917f742c4b441ab97f9c8750c58b67ef14bac28` |
| `family/zynq_ultrascale_plus/` | `clocking` | technique | 2 | 8,336 | `92ee0fd0e0d83a976bef9e1c45279d762dc53cf166ed66333e8066b4bd469071` |
| `family/zynq_ultrascale_plus/` | `dram` | function | 2 | 6,573 | `8d00e24db9e1513d93b90842af33062c52ff118cb8632f1a7c7cbde1c5c77f3a` |
| `family/zynq_ultrascale_plus/` | `dsp` | function | 1 | 5,901 | `2324d0c6da44bc00d89448e415a8db8270836e8c347774cd707b41071639cb10` |
| `family/zynq_ultrascale_plus/` | `high-speed-serial` | function | 10 | 46,871 | `de40e99055e99525a63a437d6c54ba061c2838d6b85061c59ced99b7cc709d02` |
| `family/zynq_ultrascale_plus/` | `io-standards` | device | 3 | 10,963 | `10400a26764d64e13dfc0051da53c0e0fa681a7eb94fcd0568d959bf689ad193` |
| `family/zynq_ultrascale_plus/` | `pin-planning` | device | 1 | 4,297 | `1e5d9ff23f148496d3dab78a8231cc95c2fc405a4b3d80c5ee357cc89c5d5b80` |
| `family/zynq_ultrascale_plus/` | `power-config` | function | 2 | 5,362 | `1430521d662229ecb22e718fd74df8302a85726ad55691690ee35fd510a58fec` |
| `family/zynq_ultrascale_plus/` | `primitives` | device | 3 | 13,090 | `7c4509334739829ca6c289d01ae6916ad2a413fda0cca7b00107e758b509c1c4` |
| `family/zynq_ultrascale_plus/` | `reset` | technique | 2 | 6,660 | `eb3dc4d7f95a91c729a0ff6f9f70da084268ba0644ca7cd881231c14bf4e5a4c` |
| `functions/` | `buses-axi` | function | 1 | 4,250 | `d00940b597d88f7df859b76a1d8446e2a2de54cda296ca6b6a5a139778e7a695` |
| `functions/` | `caches-and-dma` | function | 1 | 4,511 | `966294937adb7b877a6c793f830d3a278d0b47db370d231fbae2d741e2660b89` |
| `functions/` | `crc-and-line-codes` | function | 1 | 4,502 | `b0dbc8ee1924fe9ef3a335b0a531c61f026e08bf2c0bcd0589e547c6168a8b70` |
| `functions/` | `crypto` | function | 1 | 4,493 | `570ffd28b9f46568accae2fffede4e239ffd9e0d096779a203297a82e13bcfee` |
| `functions/` | `dsp` | function | 2 | 7,924 | `cf2af6c7904f2ffcd27aed526c64d382a1339273aaa116126e6f3240022cc133` |
| `functions/` | `on-chip-memory` | function | 2 | 8,547 | `794d37f27a48727da47794adfad43fe0b4a680682f7f939d02b825adfaa28f7b` |
| `functions/` | `serial-buses` | function | 2 | 8,328 | `035238ea6a7f94ab7202c98c0d6e813a5c2c25066f7fb7d7a029d9d5dc49e15c` |
| `functions/` | `video` | function | 1 | 3,401 | `4a8f1d4d9b5b4414ad07a753e2aa7d8e37b58285478e14c2aeca8fd04739b069` |
| `procedures/` | `board-onboarding` | procedure | 1 | 5,285 | `6994af76389f07628736ade90381fe9cbaa272a4862bbb48c760966db50e59f4` |
| `procedures/` | `ultrafast` | procedure | 10 | 41,418 | `70ed44173d32eb2e86ce473780cb6216985c5c6d6094f283ae2c440f20959c61` |
| `procedures/` | `verification-stages` | procedure | 4 | 12,046 | `a27d6ed9f50dc94a5f9a1ad6c67250fb068a7eb725d4038a2a95338cfa4f5766` |
| `techniques/` | `arbitration-and-muxing` | technique | 1 | 3,922 | `a02dbb12426160a6cc68e2f63d4bfb2549b90803d5b6d2d7fba53eee1ecbcc2a` |
| `techniques/` | `arithmetic` | technique | 1 | 4,085 | `bf6c6ea120e886b8a2a42ec4d856de4db09560cbf1e9f3c6551f917f26548cd2` |
| `techniques/` | `cdc` | technique | 1 | 4,139 | `5dfd4b5cc4840d1f425855831b01bfbe124e0670b5a8e9d77afd6872f5edd69e` |
| `techniques/` | `clocking` | technique | 1 | 3,779 | `f274c0b3b32d34085a740ce2d492f200b1d8bca493d6d12d7128ba49f060139f` |
| `techniques/` | `counters-and-timers` | technique | 1 | 3,730 | `2f99ffd7e792441827c5902b886758ace3ef7fc6569f45b68f2a9083b25f9392` |
| `techniques/` | `debugging` | technique | 1 | 4,316 | `fe39950fd33f279b18ab6c2dcadd2713e70692dcb8056b543f00d1754ae4e707` |
| `techniques/` | `existing-code` | technique | 2 | 8,710 | `4b97ec4eefa051bee210505656ab5431420ebc31b6ca3464ae944e1cd742b6ac` |
| `techniques/` | `fifo` | technique | 1 | 4,208 | `5e99af63addc44f30463a7318b1fd7df08906a63bbb792bdb552d24bb8c1381f` |
| `techniques/` | `fsm` | technique | 1 | 4,112 | `b410766da6891f27afb6d6b65279ce53ed5ccf74f8853b821c4fae158cc7774d` |
| `techniques/` | `hardware-algorithms` | technique | 1 | 4,533 | `18674fe906047ee7b9f4d2c1131cf969757623ebcb784a1f14db951a89486e27` |
| `techniques/` | `integration` | technique | 2 | 8,636 | `e861e04e0999ba8384c7f31493560f660781c3c44e6b411f8279e1b941925fa2` |
| `techniques/` | `pipelining-handshakes` | technique | 2 | 8,262 | `252474b332f3ecf7b5ff51c4f29e5a6e51fc8265129eeabcb7bd3d1805eeca79` |
| `techniques/` | `reset` | technique | 2 | 8,694 | `ec6ff990846c36760bd0e45687429822c6b984ecc4f6430fca135abe810739da` |
| `techniques/` | `rtl-coding` | technique | 2 | 8,762 | `fc60cb41e441b520690e622e80508d182b110d07304c4feeb2158598f907dc65` |
| `techniques/` | `spec-reading` | technique | 1 | 4,480 | `d03339fa8300f69cdb3e9498800a547ebf9e398845a78a169d4427e858f556ff` |
| `techniques/` | `timing-concepts` | technique | 1 | 4,302 | `c2d22b0cf915c2a4d975f7ad1a254225c048181a09186685606a4574a20390b9` |
| `techniques/` | `verification` | technique | 1 | 4,312 | `485f44073079aeccea0f789f39331eadf038652801a54f5cf4af63f37dc12dd6` |
| `vendor/amba_axi/` | `amba` | tool-flow | 9 | 34,898 | `ccf425bc3cf1c3c03375ece826aceb7dc6fdab2021210cba0dc8b7413a40243e` |
| `vendor/amba_axi/` | `ip-cores` | tool-flow | 6 | 27,020 | `3c287da6a0845e68f85765f13a0009252387ac3e839fbff8f38ca38995d8e5c8` |
| `vendor/amba_axi/` | `simulation` | tool-flow | 3 | 14,418 | `c15a4b51e6f1555a3b25d7261a4efffdb8f3cca0b2f5d43ec50fd135f0759f17` |
| `vendor/amd_constraints/` | `constraints` | tool-flow | 10 | 53,387 | `9efd9a5029988224661cf887982aff0ae15a99055e0445fd42a4180a14db74ff` |
| `vendor/amd_ip_cores/` | `ip-cores` | tool-flow | 10 | 44,128 | `a59843f7b7915ec6759d4a20bcb5e00c9f7f247794cbcd59df83bf8c8a8d803a` |
| `vendor/assurance/` | `assurance-traceability` | tool-flow | 5 | 21,795 | `c9e18a29170a0eed9471ae9df0f9174d4e872ddfd486aa81d88266c3f24d153b` |
| `vendor/build_reproducibility/` | `build-reproducibility` | tool-flow | 3 | 11,774 | `8da925a1e9cafe00986be6c720a63959f46732d796e46165e8e12b6dbe061470` |
| `vendor/free_simulators/` | `simulation` | tool-flow | 4 | 14,449 | `cb3be883de11e549bd074c404ecf8162f53426b1f18eec668024224b064a2ab9` |
| `vendor/hil_verification/` | `hardware-in-the-loop` | tool-flow | 4 | 14,502 | `a96afe96bcc38b0c5ca432d1247b12770616d1e2b07627b8fd894b3c53abce43` |
| `vendor/hw_sw_codesign/` | `hw-sw-codesign` | tool-flow | 6 | 35,332 | `0fd548d7855a914a94f10bd61457ba9bc1157f3a215602aa6ec833eabdec292f` |
| `vendor/packet_processing/` | `packet-processing` | tool-flow | 5 | 22,443 | `3e51704007434eb4bb3d3b8b7659ac7dc6ffb456b69348d703094554f92095c1` |
| `vendor/ross_distilled/` | `clocking-ip` | tool-flow | 1 | 4,495 | `9cb66d5f9a42742c53be67e8270c1c81229132dc49ba1602986b9ecd4044e13f` |
| `vendor/ross_distilled/` | `constraints` | tool-flow | 1 | 4,495 | `2dfb95cff49e1da9a6edf6b2d4dc192306f6bffd1d363326b2655871979ecd57` |
| `vendor/ross_distilled/` | `debug-ila-vio` | tool-flow | 2 | 7,023 | `2be1ea67875613b39f7fa6cb9d7c0c4abd49a0c82599b7f1e69d992e72a717af` |
| `vendor/ross_distilled/` | `drc-and-cdc-reports` | tool-flow | 1 | 4,263 | `c3f669e75a9d18ffea52b27880868c26b28c37ebcea089faa66d9b40f987bd06` |
| `vendor/ross_distilled/` | `lint` | tool-flow | 2 | 8,310 | `95cc4d7d8a2fa6f590f9f5d503d1d2416766023ca448333029a2fb43475f6664` |
| `vendor/ross_distilled/` | `non-project-flow` | tool-flow | 2 | 6,907 | `665264ec5caf2df20fae50174c8b08ea02afb9a82b0b314676e0356fd58e4d0e` |
| `vendor/ross_distilled/` | `simulation` | tool-flow | 1 | 4,310 | `80dc14d75b047f67d705c3d891a3bd7c25bea8782da8f1bdc4363ba61661a648` |
| `vendor/ross_distilled/` | `timing-methodology` | tool-flow | 6 | 27,004 | `0c0c4f944e7c0452eecf58e7f349044312262268bd07a06ae65d66f815b497a9` |
| `vendor/vhdl_design/` | `vhdl` | tool-flow | 5 | 25,498 | `64ece802e694f7c3a271719477b7c3d8d6a6decaed40b4cbc06005b127e22055` |
| `vendor/vhdl_verification/` | `simulation` | tool-flow | 3 | 12,576 | `52c0df56b655e471dc750785e9dbc2a59ae59fe6141635ec60d3842953392475` |
| `vendor/vivado_synthesis/` | `synthesis-attributes` | tool-flow | 4 | 20,798 | `f289bdc6778926951283d8bd4075c0893d359bdcc600b359d0aaeb78fda9cdc2` |
| `vendor/vivado_synthesis/` | `timing-methodology` | tool-flow | 1 | 5,827 | `873cf6cae5a8eb79af076d496512670e30c481ae0ad06da5fb1971a1e32fb6de` |

## Sources, per unit

The guide editions below are the ones each layer was written from (a provenance record). Their 2026.1 revisions were reviewed
section by section in the private repo's `reports/doc_review_2026.1.md`, and the skills that cite a revised section were re-checked.

- `techniques/`, `functions/`: RTL_Knowledge_Pack `v3.0`: 33 vendor-neutral RTL skills (spec reading to caches, ciphers, DSP, serial links, display timing; v3.0 adds RTL implementation skills from AMD UG949 chapter 3). Textbooks, IEEE 1800, AMBA, NIST FIPS, IEEE 802.3, NXP UM10204, ITU-T, VESA DMT.
- `vendor/ross_distilled/`: 9 skills mined from AMD Ross (MIT) at the commit above, rewritten for the batch non-project flow on Vivado 2025.2; 5 gap skills from AMD UG835, UG894, UG903, UG906, UG949 (v2025.2), UG901, UG474, UG479.
- `vendor/ross_shipped/`: AMD Ross `skills/` tree, unchanged, with its MIT LICENSE.
- `family/artix7/`: (04h adds the configuration, power-rail, XADC and DDR2 memory-interface skills from the 7-series documents downloaded for that brief) AMD UG474 v1.9, UG473 v1.14, UG479 v1.10, UG472 v1.14, UG471 v1.10, DS181 v1.27.1 (-1 speed grade), UG901/UG949 v2025.2.
- `device/xc7a100tcsg324-1/`: the xc7a100t resource counts and csg324 package, bank and clock-pin facts, and XADC and configuration pins (04h), from the AMD 7-series data sheets and package pin files, in our own words.
- `board/nexys_a7_100t/`: Digilent Nexys A7 reference manual (PDF rev. 2019-07-10 and the 2024 web page), schematic Rev D.0 (D.2, D.3 compared) and master XDC; data sheets of the ADT7420, ADXL362, SPK0833LM4H, AD8592, ADP121, ADP2118, ADP2138, LAN8720A, PIC24FJ256GB110 family, S25FL128S, S25FL127S, Micron 1Gb DDR2; AMD UG470 v1.17. Board facts confirmed on the owner's board by four self-check designs (`results/board_v2/`).
- `procedures/`: the board-onboarding procedure as carried out in brief 04c (this repo's `boards/nexys_a7_100t/`, `tools/inventory_check.py`, `flow/board_check.py`, `designs/b2_*`); the nine UltraFast stage procedures (04e) from AMD UG949 v2025.2 (with UG906 and UG835 v2025.2 for `report_qor_assessment` and rule ids), cited to chapter and section, with the thresholds `flow/gates.py` applies ([docs/methodology.md](../docs/methodology.md)).
- `library/`: 1,783 chunks (04h added 15): 34 of our summaries of the AMD/Digilent documents above, and the full Ross markdown text (1,734 chunks); each chunk carries its section ids. Offline BM25; used only by the skills-plus-library arm.

## How F3 uses them

Knowledge depth arms load by axis: no pack; `generic` (techniques + functions); `generic` + `vendor/ross_shipped`
or `vendor/ross_distilled`; and those plus `family/artix7`, `device/xc7a100tcsg324-1` and `board/nexys_a7_100t`. A section can also be
loaded alone (its own hash above). An arm that preloads all of `generic` reads about 34,000 tokens; arms that load
skills on demand read the root `INDEX.md` or a section `INDEX.md` and the bodies they pick, and a task's skills
can be chosen deterministically by `tools/select_skills.py` (by family, board and section ids). The `library` is a
separate add-on (skills only against skills plus library). Each scored run records the hashes it loaded; a run
whose hashes differ from this table is not a scored run.

The human debug playbook ([docs/debug_playbook.md](../docs/debug_playbook.md)) is not a pack and is never given
to the agent in scored runs.

## Re-pins of 2026-11-02 (04h family and device layers; generic v3.0)

Two private-bank PRs changed pins on 2026-11-02. PR #7 (brief 04h, `217c751`) added four skills to `family/artix7/`
(configuration, power rails and decoupling, XADC, DDR2 memory interface), a new `device` axis with
`device/xc7a100tcsg324-1/` (three skills) and 15 library chunks; `SECTIONS.yaml` and the root `INDEX.md` changed (no new
section ids). PR #8 (`d6679f5`) re-pinned the generic layer to RTL_Knowledge_Pack `v3.0` (`b2ae875`): 33 skills,
the `generic` budget raised from 120,000 to 152,000 bytes. Units whose hash did not change: `vendor/*`, `board/nexys_a7_100t/`
and `procedures/`. Every hash above was recomputed from the bank at `d6679f5` with `sha256sum` and
`python3 tools/hash_layers.py --json --sections`. Scored runs made before this date carry the older generic hashes
(`d854ada1…`, `SECTIONS.yaml` `764efbbe…`, `INDEX.md` `629b0ba2…`) and stay valid for the pins they recorded.

## The UltraFast stage procedures (2026-10-31, 04e)

The procedures unit gained a second section, `ultrafast`, with nine skills, one per stage of AMD's UltraFast
Design Methodology (UG949 v2026.1): board and device planning, RTL design creation, constraints, synthesis,
implementation, timing closure, power closure, DRC closure, configuration and debug. Each gives the stage's exit
checks as exact Tcl commands with thresholds (the same checks `flow/gates.py` applies, stage by stage; see
[docs/methodology.md](../docs/methodology.md) for the mapping and the deviations from UG949), common failures and
version notes, cited to UG949 chapter and section. A procedure section may now hold several skills
(`procedures/<section>/<skill>/SKILL.md`), and the procedures unit has a 40,000-byte skill budget. Only
`procedures/`, `SECTIONS.yaml` (one new id) and the root `INDEX.md` changed; every other unit's hash is as in 04c.

## Board layer v2 and procedures (2026-10-31, 04c)

The board layer gained one skill per reachable peripheral (sensors, audio, Ethernet, USB HID, microSD, the
configuration flash read-only), filed under the existing section ids, and the bank gained its first procedure,
`board-onboarding`, written so the KV260 (F6) and third-party boards (D1) can be onboarded the same way. One
existing board skill (`nexys-a7-power-config-and-ddr2`) was edited because the board moved to wall power and the
power gate changed. Only `board/nexys_a7_100t/`, the new `procedures/` and the root `INDEX.md` changed; every
other unit's hash and `SECTIONS.yaml` are as in 04d. The board-layer facts are checked in this repo:
[boards/nexys_a7_100t/inventory.yaml](../boards/nexys_a7_100t/inventory.yaml) (by `tools/inventory_check.py` in
CI) and on the board ([results/board_v2](../results/board_v2/README.md)).

## Why the bank was sectioned (2026-10-31, 04d)

By owner decision the bank keeps separate sections for each design technique, functional area, device family and
board. The skills moved into section folders with no change to any skill body; only paths and front matter
changed (tests compare every body with the F1A2 commit). `generic/` became `techniques/` + `functions/`, so its
F1A2 hash (`eb2da1ef…`) is superseded by the `generic` bundle hash, and the moved units' hashes changed with their
paths. The budget now counts skill files only: with one index per section, the generic indexes come to about
10,700 bytes, and a selection loads skill files, not indexes. `vendor/ross_shipped/` is unchanged; the library's
chunk text and search index are unchanged, and its hash moved only because each chunk now records its sections.

## Why generic changed (2026-10-31, F1A2)

Until F1A2 there were two generic RTL packs: the private RTL_Knowledge_Pack (25 skills at `v2.0`) and this
project's `generic/` (19 skills). Three topics overlapped. By owner decision RTL_Knowledge_Pack is now the single
generic source: the generic RTL parts of the four skills F1A had written were moved into it (tag `v2.1`, three new
skills; CRC/LFSR was already covered), and `generic/` became a pinned, converted copy of that tag. The board facts
moved to a new `board/nexys_a7_100t/` layer, so `family/` is the device only. The generic budget went from 80,000
to 120,000 bytes, with each skill file capped at 6,000, because skills load on demand. The F1A hashes
(generic `9da7878f…`, family `ff0e0836…`) are superseded; the other three layers are unchanged.
