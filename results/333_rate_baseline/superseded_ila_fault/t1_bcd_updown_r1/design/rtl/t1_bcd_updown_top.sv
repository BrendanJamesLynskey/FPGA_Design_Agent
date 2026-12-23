// Board top: decimal up/down counter with debounced buttons, step select, display and test shell.
module t1_bcd_updown_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 1000000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          REFRESH_BITS    = 16
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNU,
    input  logic        BTND,
    input  logic [15:0] SW,
    output logic [15:0] LED,
    output logic [7:0]  AN,
    output logic        CA,
    output logic        CB,
    output logic        CC,
    output logic        CD,
    output logic        CE,
    output logic        CF,
    output logic        CG,
    output logic        DP,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    // reset: asynchronous assert, synchronous release; active high inside (inverted once here)
    logic rst_n_sync, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_arst(rst_n_sync), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_sync;

    // button and switch levels into the clock domain. SRC_INPUT_REG=1 (same clock as source) puts
    // one input register in front of the synchroniser, so the flow's port false path does not
    // fully cover the XPM's own false path on the synchroniser D pins.
    logic btnu_s, btnd_s;
    logic [1:0] sw_s;
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(1), .WIDTH(4)) u_in_sync (
        .dest_out({btnu_s, btnd_s, sw_s}), .dest_clk(CLK100MHZ), .src_clk(CLK100MHZ),
        .src_in({BTNU, BTND, SW[2:1]}));

    logic up_press, dn_press;
    btn_debounce #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_db_up (
        .clk(CLK100MHZ), .rst(rst), .din(btnu_s), .press(up_press));
    btn_debounce #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_db_dn (
        .clk(CLK100MHZ), .rst(rst), .din(btnd_s), .press(dn_press));

    // step is taken from the synchronised switches in the clock the press pulse is used
    logic [3:0] step;
    always_comb begin
        case (sw_s)
            2'b00:   step = 4'd1;
            2'b01:   step = 4'd2;
            2'b10:   step = 4'd5;
            default: step = 4'd10;
        endcase
    end

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h42434455), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic [13:0] count;
    logic [7:0]  wraps;
    logic [15:0] bcd;
    logic        wr_count, wr_wraps;
    logic [31:0] wr_value;

    win_regs u_win (
        .clk(CLK100MHZ), .rst(rst), .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata),
        .count(count), .bcd(bcd), .wraps(wraps), .step(step),
        .wr_count(wr_count), .wr_value(wr_value), .wr_wraps(wr_wraps));

    bcd_counter u_cnt (
        .clk(CLK100MHZ), .rst(rst), .press_up(up_press), .press_dn(dn_press), .step(step),
        .wr_count(wr_count), .wr_value(wr_value), .wr_wraps(wr_wraps),
        .count(count), .wraps(wraps), .bcd(bcd));

    logic [6:0] seg_n;
    seg_display #(.REFRESH_BITS(REFRESH_BITS)) u_disp (
        .clk(CLK100MHZ), .rst(rst), .bcd(bcd), .an(AN), .seg_n(seg_n));

    assign {CG, CF, CE, CD, CC, CB, CA} = seg_n;
    assign LED = {2'b00, count};
    // DP is off (high). The unused switches are folded in as a term that is always 0, so they are read.
    assign DP  = ~(&{1'b0, SW[15:3], SW[0]});
endmodule
