// Binds the port-level checker into the bench wrapper (compiled last by the flow's cocotb runner).
bind t2_i2c_tb i2c_scanner_checker u_i2c_scanner_checker (
  .clk (CLK100MHZ),
  .rst (!CPU_RESETN),
  .led (LED),
  .scl (scl_bus),
  .sda (sda_bus)
);
