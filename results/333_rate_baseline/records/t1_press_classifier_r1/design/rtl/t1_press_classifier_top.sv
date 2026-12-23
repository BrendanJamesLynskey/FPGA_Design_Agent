module t1_press_classifier_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 100000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          LONG_CYCLES     = 50000000,
    parameter int          TICK_CYCLES     = 100000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNC,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    logic        rstn_s;
    logic        rst;
    logic        btn_s;
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] unused_win_wdata;   // any write value clears the count; data not used
    logic [31:0] win_rdata;

    // asynchronous assert, synchronous release (active low out); inverted once to active high inside
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)
    ) u_rst (
        .dest_arst(rstn_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = !rstn_s;

    // Button synchroniser is not reset: it must sample from the first clock after the
    // reset release so the press length matches the reference model.
    sync2 u_btn_sync (.clk(CLK100MHZ), .rst(1'b0), .d(BTNC), .q(btn_s));

    press_core #(
        .DEBOUNCE_CYCLES(DEBOUNCE_CYCLES), .LONG_CYCLES(LONG_CYCLES), .TICK_CYCLES(TICK_CYCLES)
    ) u_core (
        .clk(CLK100MHZ), .rst(rst), .btn_s(btn_s),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_rdata(win_rdata), .led(LED));

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h50525343), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(unused_win_wdata), .win_rdata(win_rdata));
endmodule
