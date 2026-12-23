// Register-port core of the asynchronous FIFO soak: the one simulated toplevel.
//   clk     25 MHz  writer + register bus (h_* port)
//   clk_rd  156.25 MHz reader (GT reference clock through BUFG_GT in the top)
//   rst     active-high, asynchronous input; each domain takes it through xpm_cdc_async_rst
//           (asynchronous assert, synchronous release).
// All registers live in p5_wr_domain (clk) and p5_rd_domain (clk_rd); this module holds only the
// reset synchronisers, the FIFO and the CDC primitives.
// BUILD (USR_ACCESSE2) is read here so that the core is complete as a simulation toplevel.
module p5_async_fifo_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20950001,
    parameter logic [30:0] PRBS_SEED = 31'h7FFFFFFF,
    parameter int          SLOW_READ_PERIOD_CYCLES = 8,
    parameter int          ADDR_WIDTH = 9
) (
    input  logic        clk,
    input  logic        clk_rd,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led
);
    localparam int PW = ADDR_WIDTH + 1;

    logic rst_w, rst_r;

    // reset synchronisers, one per clock domain
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_w (
        .dest_clk(clk), .src_arst(rst), .dest_arst(rst_w));
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_r (
        .dest_clk(clk_rd), .src_arst(rst), .dest_arst(rst_r));

    // BUILD word (CFGCLK and DATAVALID are not used)
    logic [31:0] build_word;
    USR_ACCESSE2 u_usr (.DATA(build_word));

    // writer-side nets
    logic                 mem_we;
    logic [ADDR_WIDTH-1:0] mem_waddr;
    logic [31:0]          mem_wdata;
    logic [PW-1:0]        wptr, rptr_s;
    logic                 run_w, slow_w, err_s, hs_req;
    logic [3:0]           clr_w, inj_w, snap_w;
    logic [95:0]          hs_data;
    // reader-side nets
    logic                 mem_re;
    logic [ADDR_WIDTH-1:0] mem_raddr;
    logic [31:0]          mem_rdata;
    logic [PW-1:0]        rptr, wptr_s;
    logic                 run_r, slow_r, err_r, hs_send, hs_rcv;
    logic [3:0]           clr_r, inj_r, snap_r;
    logic [95:0]          hs_hold;

    p5_wr_domain #(.DESIGN_ID(DESIGN_ID), .PRBS_SEED(PRBS_SEED), .ADDR_WIDTH(ADDR_WIDTH)) u_wr (
        .clk(clk), .rst_w(rst_w),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .build_word(build_word),
        .mem_we(mem_we), .mem_waddr(mem_waddr), .mem_wdata(mem_wdata), .wptr(wptr), .rptr_s(rptr_s),
        .run_o(run_w), .slow_o(slow_w), .clr_o(clr_w), .inj_o(inj_w), .snap_o(snap_w),
        .err_s(err_s), .hs_req(hs_req), .hs_data(hs_data), .led(led));

    async_fifo #(.ADDR_WIDTH(ADDR_WIDTH), .DATA_WIDTH(32)) u_fifo (
        .wclk(clk), .we(mem_we), .waddr(mem_waddr), .wdata(mem_wdata), .wptr(wptr), .rptr_s(rptr_s),
        .rclk(clk_rd), .re(mem_re), .raddr(mem_raddr), .rdata(mem_rdata), .rptr(rptr), .wptr_s(wptr_s));

    p5_rd_domain #(.PRBS_SEED(PRBS_SEED), .SLOW_READ_PERIOD_CYCLES(SLOW_READ_PERIOD_CYCLES),
                   .ADDR_WIDTH(ADDR_WIDTH)) u_rd (
        .clk_rd(clk_rd), .rst_r(rst_r),
        .run_s(run_r), .slow_s(slow_r), .clr_s(clr_r), .inj_s(inj_r), .snap_s(snap_r), .wptr_s(wptr_s),
        .mem_re(mem_re), .mem_raddr(mem_raddr), .mem_rdata(mem_rdata), .rptr(rptr),
        .err_o(err_r), .hs_send(hs_send), .hs_rcv(hs_rcv), .hs_hold(hs_hold));

    // ---- crossings clk -> clk_rd ----
    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(1),
                           .WIDTH(2)) u_ctrl_x (
        .src_clk(clk), .src_in({slow_w, run_w}), .dest_clk(clk_rd), .dest_out({slow_r, run_r}));

    // INJECT, CLEAR and SNAPSHOT events cross as free-running counters (no pulse synchroniser)
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_clr_x (
        .src_clk(clk), .src_in_bin(clr_w), .dest_clk(clk_rd), .dest_out_bin(clr_r));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_inj_x (
        .src_clk(clk), .src_in_bin(inj_w), .dest_clk(clk_rd), .dest_out_bin(inj_r));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_snap_x (
        .src_clk(clk), .src_in_bin(snap_w), .dest_clk(clk_rd), .dest_out_bin(snap_r));

    // ---- crossings clk_rd -> clk ----
    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(1),
                           .WIDTH(1)) u_err_x (
        .src_clk(clk_rd), .src_in(err_r), .dest_clk(clk), .dest_out(err_s));

    // reader counters at SNAPSHOT: the reader holds the set and sends it by handshake
    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
                        .SRC_SYNC_FF(3), .WIDTH(96)) u_snap_hs (
        .src_clk(clk_rd), .src_in(hs_hold), .src_send(hs_send), .src_rcv(hs_rcv),
        .dest_clk(clk), .dest_ack(1'b0), .dest_req(hs_req), .dest_out(hs_data));
endmodule
