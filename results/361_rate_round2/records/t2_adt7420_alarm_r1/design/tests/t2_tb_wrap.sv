`timescale 1ns/1ps
// Bench wrapper: board pull-ups on the open-drain I2C lines and a sensor-side
// pull-low input per line.  SCL_LINE / SDA_LINE are the resolved bus levels.
module t2_tb_wrap #(
    parameter CLKS_PER_BIT   = 868,
    parameter TIMEOUT_CYCLES = 0,
    parameter QUARTER        = 250,
    parameter PERIOD_CYCLES  = 100000000
) (
    input  wire        CLK100MHZ,
    input  wire        CPU_RESETN,
    input  wire        UART_TXD_IN,
    output wire        UART_RXD_OUT,
    input  wire        TMP_INT,
    output wire [15:0] LED,
    input  wire        SENS_SCL_LOW,
    input  wire        SENS_SDA_LOW,
    output wire        SCL_LINE,
    output wire        SDA_LINE
);
    tri1 scl_n;
    tri1 sda_n;
    assign scl_n = SENS_SCL_LOW ? 1'b0 : 1'bz;
    assign sda_n = SENS_SDA_LOW ? 1'b0 : 1'bz;

    t2_adt7420_alarm_top #(
        .CLKS_PER_BIT   (CLKS_PER_BIT),
        .TIMEOUT_CYCLES (TIMEOUT_CYCLES),
        .QUARTER        (QUARTER),
        .PERIOD_CYCLES  (PERIOD_CYCLES)
    ) dut (
        .CLK100MHZ    (CLK100MHZ),
        .CPU_RESETN   (CPU_RESETN),
        .UART_TXD_IN  (UART_TXD_IN),
        .UART_RXD_OUT (UART_RXD_OUT),
        .TMP_SCL      (scl_n),
        .TMP_SDA      (sda_n),
        .TMP_INT      (TMP_INT),
        .LED          (LED)
    );

    assign SCL_LINE = scl_n;
    assign SDA_LINE = sda_n;
endmodule
