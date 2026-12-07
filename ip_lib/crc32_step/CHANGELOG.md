# crc32_step changelog

## 0.2.0 (brief 286)

- New variants `word_reg` and `byte_reg`: the operand inputs (`in_valid`, `crc_in`, `data_in`) are registered once, latency one clock more (2 and 5), II unchanged. The default and the other variants are unchanged.

## 0.1.0 (2026-11-13)

- First version (brief 64A+): two implementation variants (`word`, `byte`) behind one contract, bit-exact against `model.py` and zlib, latency and II measured, seeded faults, and a `function_unit` contract that `hwsw/cfu.py` turns into a CPU custom instruction.
- Same day, before release: the in-core cost text in `ip.yaml` (variants and limits) follows the re-run with
  timing-driven synthesis (results/64a_hwsw/core_ooc.json); no RTL change.
