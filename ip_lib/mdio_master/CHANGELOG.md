# mdio_master changelog

## 0.2.0 (brief 286)

- New variant `reg_in` (parameter `IMPL`, default `base`): the command inputs and mdio_i are registered once; busy rises one clock after go, mdio_i is sampled at the same instant on the line as before. `base` is unchanged. Bench, seeded faults at both.

## 0.1.0 (2026-11-12)

- Initial version: simulated against a Python model, seeded faults caught, formal checks (bounded except where the
  README says proved), out-of-context cost on an Artix-7 (Vivado 2026.1); not run on a board. See README.md.
