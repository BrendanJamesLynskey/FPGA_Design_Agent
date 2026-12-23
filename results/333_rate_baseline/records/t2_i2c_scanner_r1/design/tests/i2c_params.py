"""Small simulation parameters shared by the pytest entry and the cocotb bench (and the model)."""

CLKS_PER_BIT = 10
TIMEOUT_CYCLES = 400
BUILD_STAMP = 0
QUARTER = 8

# keyword arguments of flow.cocotb_run.run(parameters=...) and of Model(**PARAMS)
PARAMS = dict(CLKS_PER_BIT=CLKS_PER_BIT, TIMEOUT_CYCLES=TIMEOUT_CYCLES,
              BUILD_STAMP=BUILD_STAMP, QUARTER=QUARTER)
