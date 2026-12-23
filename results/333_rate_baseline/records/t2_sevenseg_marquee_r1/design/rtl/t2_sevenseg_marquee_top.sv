// Board top: scrolling message on the eight 7-segment digits, set up through the UART test shell.
module t2_sevenseg_marquee_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter int          SCROLL_CYCLES  = 25000000,
    parameter int          REFRESH_BITS   = 17
) (
    input  logic       CLK100MHZ,
    input  logic       CPU_RESETN,
    output logic       CA,
    output logic       CB,
    output logic       CC,
    output logic       CD,
    output logic       CE,
    output logic       CF,
    output logic       CG,
    output logic       DP,
    output logic [7:0] AN,
    input  logic       UART_TXD_IN,
    output logic       UART_RXD_OUT
);
    // asynchronous active-low button: asynchronous assert, synchronous release; active high inside
    logic rstn_sync;
    logic rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN), .dest_arst(rstn_sync));
    assign rst = ~rstn_sync;

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    logic [7:0]  seg_n;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h4D415251), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    marquee_core #(.SCROLL_CYCLES(SCROLL_CYCLES), .REFRESH_BITS(REFRESH_BITS)) u_core (
        .clk(CLK100MHZ), .rst(rst),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata),
        .seg_n(seg_n), .an_n(AN));

    assign {DP, CG, CF, CE, CD, CC, CB, CA} = seg_n;
endmodule
