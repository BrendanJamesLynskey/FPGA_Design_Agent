"""Parameter overrides shared by the pytest entry and the cocotb bench.

GATE_LEN_DEFAULT stays at the spec value (reset value is checked literally; every
measurement test writes GATE_LEN first).  Only the LED half periods are shortened.
"""
RTL_PARAMS = {
    "LED_REF_HALF_PERIOD_CYCLES": 80,
    "LED_C3_HALF_PERIOD_CYCLES": 20,
}
MODEL_PARAMS = dict(RTL_PARAMS)

REF_PERIOD_PS = 6400    # 156.25 MHz
C3_PERIOD_PS = 40000    # 25 MHz
