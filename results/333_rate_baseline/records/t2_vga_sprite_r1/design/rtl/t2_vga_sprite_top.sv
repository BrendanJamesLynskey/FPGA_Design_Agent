// t2_vga_sprite_top: bouncing 16 x 16 sprite on 640x480@60 VGA, controlled over the test shell.
module t2_vga_sprite_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0
) (
    input  logic       CLK100MHZ,
    input  logic       CPU_RESETN,
    input  logic       UART_TXD_IN,
    output logic       UART_RXD_OUT,
    output logic [3:0] VGA_R,
    output logic [3:0] VGA_G,
    output logic [3:0] VGA_B,
    output logic       VGA_HS,
    output logic       VGA_VS
);
    // reset: async assert, synchronous release; active low in, one inversion to active high
    logic rst_n_s, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_arst(rst_n_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_s;

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h53505254), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic        pix_en, frame_start, en;
    logic [9:0]  h, v;
    logic [255:0] rows_flat;
    logic [9:0]  act_x, act_y;
    logic [11:0] act_sc, act_bg;

    vga_timing u_timing (
        .clk(CLK100MHZ), .rst(rst), .pix_en(pix_en), .h(h), .v(v), .frame_start(frame_start));

    sprite_regs u_regs (
        .clk(CLK100MHZ), .rst(rst),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata),
        .frame_start(frame_start), .rows_flat(rows_flat),
        .act_x(act_x), .act_y(act_y), .act_sc(act_sc), .act_bg(act_bg), .en(en));

    logic [3:0] r_q, g_q, b_q;
    logic       hs_q, vs_q;

    sprite_render u_render (
        .clk(CLK100MHZ), .rst(rst), .pix_en(pix_en), .h(h), .v(v),
        .rows_flat(rows_flat), .act_x(act_x), .act_y(act_y),
        .act_sc(act_sc), .act_bg(act_bg), .en(en),
        .r(r_q), .g(g_q), .b(b_q), .hs(hs_q), .vs(vs_q));

    // The outputs go idle at once when the button is pressed (asynchronous assertion):
    // gated with the synchroniser output, which asserts without a clock edge.
    assign VGA_R  = rst ? 4'h0 : r_q;
    assign VGA_G  = rst ? 4'h0 : g_q;
    assign VGA_B  = rst ? 4'h0 : b_q;
    assign VGA_HS = rst ? 1'b1 : hs_q;
    assign VGA_VS = rst ? 1'b1 : vs_q;
endmodule
