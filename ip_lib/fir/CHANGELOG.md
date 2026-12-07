# fir changelog

## 0.2.0 (brief 286)

- New variants `dsp_bram_reg`, `dist_ram_reg`, `serial_reg`: the coefficient and sample inputs are held in one register each (a holding register per stream, ready from registers only); one clock more latency, II unchanged. A coefficient and a sample accepted in the same clock: the coefficient is applied first. The four earlier variants are unchanged; the differential bench now compares all seven.

## 0.1.0 (2026-11-12)

- First version: four implementation variants (`dsp_bram`, `dist_ram`, `serial`, `lut_mult`) behind one contract, bit-exact against `model.py` at four parameter points, a differential test across the variants, seeded faults, and an out-of-context characterisation on the xc7a100t.
