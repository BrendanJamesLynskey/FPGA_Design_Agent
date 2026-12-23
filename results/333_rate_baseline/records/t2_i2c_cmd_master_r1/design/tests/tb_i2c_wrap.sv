// Bench wrapper: the design top with a board-like open-drain bus.
// TMP_SCL / TMP_SDA are tri1 nets (pull-up); the bench slave can only pull them low (slv_*_low).
// If the design ever drove a line to 1 while the slave pulls it low, the net resolves to X and the bench flags it.
module tb_i2c_wrap #(
    parameter CLKS_PER_BIT = 868,
    parameter TIMEOUT_CYCLES = 100000000,
    parameter BUILD_STAMP = 0,
    parameter QUARTER = 250
) (
    input  wire CLK100MHZ,
    input  wire CPU_RESETN,
    input  wire UART_TXD_IN,
    output wire UART_RXD_OUT,
    input  wire slv_scl_low,
    input  wire slv_sda_low,
    output wire bus_scl,
    output wire bus_sda
);
    tri1 scl_net;
    tri1 sda_net;
    assign scl_net = slv_scl_low ? 1'b0 : 1'bz;
    assign sda_net = slv_sda_low ? 1'b0 : 1'bz;

    t2_i2c_cmd_master_top #(
        .CLKS_PER_BIT(CLKS_PER_BIT),
        .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .BUILD_STAMP(BUILD_STAMP),
        .QUARTER(QUARTER)
    ) dut (
        .CLK100MHZ(CLK100MHZ),
        .CPU_RESETN(CPU_RESETN),
        .TMP_SCL(scl_net),
        .TMP_SDA(sda_net),
        .UART_TXD_IN(UART_TXD_IN),
        .UART_RXD_OUT(UART_RXD_OUT)
    );

    assign bus_scl = scl_net;
    assign bus_sda = sda_net;
endmodule
