// t2_spi_master_modes_top.sv: SPI master on Pmod JB with test-shell registers.
module t2_spi_master_modes_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0
) (
    input  logic CLK100MHZ,
    input  logic CPU_RESETN,
    input  logic UART_TXD_IN,
    output logic UART_RXD_OUT,
    output logic JB1,   // chip select, active low
    output logic JB2,   // MOSI
    input  logic JB3,   // MISO
    output logic JB4    // SCLK
);
    logic rst;          // active high; asserts asynchronously, releases synchronously
    logic rst_async;
    assign rst_async = ~CPU_RESETN;   // the one inversion of the reset

    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)
    ) u_rst_sync (
        .dest_arst(rst), .dest_clk(CLK100MHZ), .src_arst(rst_async));

    logic miso_sync;
    xpm_cdc_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)
    ) u_miso_sync (
        .dest_out(miso_sync), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(JB3));

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h5350494D), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic        start, busy, done_set;
    logic [15:0] start_data, div, rx_data;
    logic [5:0]  ctrl;
    logic        cs_n, mosi, sclk;

    spi_regs u_regs (
        .clk(CLK100MHZ), .rst(rst),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata),
        .start(start), .start_data(start_data), .ctrl(ctrl), .div(div),
        .busy(busy), .done_set(done_set), .rx_data(rx_data), .cs_n(cs_n));

    spi_core u_core (
        .clk(CLK100MHZ), .rst(rst), .start(start), .start_data(start_data),
        .ctrl(ctrl), .div(div), .miso_sync(miso_sync),
        .busy(busy), .done_set(done_set), .rx_data(rx_data),
        .cs_n(cs_n), .mosi(mosi), .sclk(sclk));

    // Reset takes effect on the pins at once (spec: CPU_RESETN asserts asynchronously):
    // the reset flop chain asserts asynchronously, so gating the pins with it needs no clock edge.
    assign JB1 = cs_n | rst;
    assign JB2 = mosi & ~rst;
    assign JB4 = sclk & ~rst;
endmodule
