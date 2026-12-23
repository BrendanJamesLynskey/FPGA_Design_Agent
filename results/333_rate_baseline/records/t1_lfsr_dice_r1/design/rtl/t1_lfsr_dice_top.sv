// t1_lfsr_dice_top: electronic dice on the Nexys A7-100T.
module t1_lfsr_dice_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 1000000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          REFRESH_BITS    = 17
) (
    input  logic       CLK100MHZ,
    input  logic       CPU_RESETN,
    input  logic       BTNC,
    input  logic       UART_TXD_IN,
    output logic       UART_RXD_OUT,
    output logic       CA,
    output logic       CB,
    output logic       CC,
    output logic       CD,
    output logic       CE,
    output logic       CF,
    output logic       CG,
    output logic       DP,
    output logic [7:0] AN
);
    logic rst_n_sync, rst;
    logic btn_sync, press;
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    logic [2:0]  roll;
    logic [7:0]  an_q;
    logic [6:0]  seg_q;
    logic [15:0] wd_hi_unused;

    // asynchronous assert, synchronous release; active-low out, inverted once here
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_arst(rst_n_sync), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_sync;

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_btn_sync (
        .dest_out(btn_sync), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(BTNC));

    btn_debounce #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_deb (
        .clk(CLK100MHZ), .rst(rst), .level_in(btn_sync), .press(press));

    assign wd_hi_unused = win_wdata[31:16];

    lfsr_core u_core (
        .clk(CLK100MHZ), .rst(rst), .press(press),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .wd16(win_wdata[15:0]), .win_rdata(win_rdata), .roll_o(roll));

    display_mux #(.REFRESH_BITS(REFRESH_BITS)) u_disp (
        .clk(CLK100MHZ), .rst(rst), .roll(roll), .an(an_q), .seg(seg_q));

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h44494345), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // display goes dark on the asynchronous assertion of reset (rst asserts asynchronously)
    assign AN = rst ? 8'hFF : an_q;
    assign {CA, CB, CC, CD, CE, CF, CG} = seg_q;
    assign DP = 1'b1;
endmodule
