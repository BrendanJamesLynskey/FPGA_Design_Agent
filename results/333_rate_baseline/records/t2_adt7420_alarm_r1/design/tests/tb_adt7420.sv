// Bench wrapper: resolves the open-drain I2C lines (board pull-ups modelled with tri1) so that the
// cocotb bench can act as the ADT7420 slave. The design under test is instantiated unchanged.
module tb_adt7420 #(
    parameter CLKS_PER_BIT    = 868,
    parameter TIMEOUT_CYCLES  = 100000,
    parameter BUILD_STAMP     = 0,
    parameter QUARTER         = 250,
    parameter PERIOD_CYCLES   = 25000000
) (
    input  wire        CLK100MHZ,
    input  wire        CPU_RESETN,
    input  wire        TMP_INT,
    input  wire        scl_slave_lvl,   // 1 = slave releases SCL, 0 = slave pulls it low
    input  wire        sda_slave_lvl,   // 1 = slave releases SDA, 0 = slave pulls it low
    input  wire        UART_TXD_IN,
    output wire        UART_RXD_OUT,
    output wire [15:0] LED,
    output wire        scl_bus,
    output wire        sda_bus
);
    tri1 scl_w;
    tri1 sda_w;

    assign scl_w = scl_slave_lvl ? 1'bz : 1'b0;
    assign sda_w = sda_slave_lvl ? 1'bz : 1'b0;
    assign scl_bus = scl_w;
    assign sda_bus = sda_w;

    t2_adt7420_alarm_top #(
        .CLKS_PER_BIT   (CLKS_PER_BIT),
        .TIMEOUT_CYCLES (TIMEOUT_CYCLES),
        .BUILD_STAMP    (BUILD_STAMP),
        .QUARTER        (QUARTER),
        .PERIOD_CYCLES  (PERIOD_CYCLES)
    ) dut (
        .CLK100MHZ    (CLK100MHZ),
        .CPU_RESETN   (CPU_RESETN),
        .TMP_SCL      (scl_w),
        .TMP_SDA      (sda_w),
        .TMP_INT      (TMP_INT),
        .LED          (LED),
        .UART_TXD_IN  (UART_TXD_IN),
        .UART_RXD_OUT (UART_RXD_OUT)
    );
endmodule
