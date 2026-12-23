// Register-port core of the 32-tap symmetric FIR: clk is the register bus clock (clk_25), clk_dp the datapath clock.
// Structure only: the clk_25 block, the clk_dp block, the two sample RAMs (independent-clock XPM RAMs, the two
// asynchronous FIFOs are these RAMs plus gray-coded pointer counters) and the gray counter crossings.
module p4_fir_dsp_core (
    input  logic        clk,
    input  logic        clk_dp,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    assign sfp_tx_disable = 1'b1;

    // BUILD: the bitstream's USR_ACCESS word
    logic [31:0] build_word;
    logic        cfg_clk;
    logic        cfg_valid;
    logic        unused_cfg;
    USR_ACCESSE2 u_usr (.CFGCLK(cfg_clk), .DATA(build_word), .DATAVALID(cfg_valid));
    assign unused_cfg = cfg_clk ^ cfg_valid;

    // clk_25 side
    logic        in_we;
    logic [10:0] in_waddr;
    logic [15:0] in_wdata;
    logic [10:0] out_raddr;
    logic [15:0] out_rdata;
    logic [15:0] w25;
    logic [3:0]  clr25, run25;
    logic [15:0] pop25;
    logic [31:0] prod_seen, sat_seen;
    logic [15:0] cons_seen;
    logic [3:0]  rdone_seen, ack_seen;

    // clk_dp side
    logic [15:0] w_dp, pop_dp;
    logic [3:0]  clr_dp, run_dp;
    logic [10:0] in_raddr;
    logic [15:0] in_rdata;
    logic        out_we;
    logic [10:0] out_waddr;
    logic [15:0] out_wdata;
    logic [31:0] prod_dp, sat_dp;
    logic [15:0] cons_dp;
    logic [3:0]  rdone_dp, ack_dp;

    p4_fir_regs u_regs (
        .clk       (clk),
        .h_we      (h_we),
        .h_re      (h_re),
        .h_addr    (h_addr),
        .h_wdata   (h_wdata),
        .h_rdata   (h_rdata),
        .build_word(build_word),
        .led       (led),
        .in_we     (in_we),
        .in_waddr  (in_waddr),
        .in_wdata  (in_wdata),
        .out_raddr (out_raddr),
        .out_rdata (out_rdata),
        .w_o       (w25),
        .clr_o     (clr25),
        .run_o     (run25),
        .pop_o     (pop25),
        .prod_seen (prod_seen),
        .sat_seen  (sat_seen),
        .cons_seen (cons_seen),
        .rdone_seen(rdone_seen),
        .ack_seen  (ack_seen)
    );

    p4_fir_dp u_dp (
        .clk_dp   (clk_dp),
        .w_dp     (w_dp),
        .clr_dp   (clr_dp),
        .run_dp   (run_dp),
        .pop_dp   (pop_dp),
        .in_raddr (in_raddr),
        .in_rdata (in_rdata),
        .out_we   (out_we),
        .out_waddr(out_waddr),
        .out_wdata(out_wdata),
        .prod_o   (prod_dp),
        .sat_o    (sat_dp),
        .cons_o   (cons_dp),
        .rdone_o  (rdone_dp),
        .ack_o    (ack_dp)
    );

    // input FIFO storage: written in clk_25, read in clk_dp (2 clocks)
    logic unused_in_err_s, unused_in_err_d;
    xpm_memory_sdpram #(
        .ADDR_WIDTH_A(11), .ADDR_WIDTH_B(11), .BYTE_WRITE_WIDTH_A(16), .CLOCKING_MODE("independent_clock"),
        .MEMORY_PRIMITIVE("block"), .MEMORY_SIZE(32768), .READ_DATA_WIDTH_B(16), .READ_LATENCY_B(2),
        .WRITE_DATA_WIDTH_A(16)
    ) u_in_ram (
        .sleep(1'b0), .clka(clk), .ena(1'b1), .wea(in_we), .addra(in_waddr), .dina(in_wdata),
        .injectsbiterra(1'b0), .injectdbiterra(1'b0),
        .clkb(clk_dp), .rstb(1'b0), .enb(1'b1), .regceb(1'b1), .addrb(in_raddr), .doutb(in_rdata),
        .sbiterrb(unused_in_err_s), .dbiterrb(unused_in_err_d)
    );

    // output FIFO storage: written in clk_dp, read in clk_25 (1 clock)
    logic unused_out_err_s, unused_out_err_d;
    xpm_memory_sdpram #(
        .ADDR_WIDTH_A(11), .ADDR_WIDTH_B(11), .BYTE_WRITE_WIDTH_A(16), .CLOCKING_MODE("independent_clock"),
        .MEMORY_PRIMITIVE("block"), .MEMORY_SIZE(32768), .READ_DATA_WIDTH_B(16), .READ_LATENCY_B(1),
        .WRITE_DATA_WIDTH_A(16)
    ) u_out_ram (
        .sleep(1'b0), .clka(clk_dp), .ena(1'b1), .wea(out_we), .addra(out_waddr), .dina(out_wdata),
        .injectsbiterra(1'b0), .injectdbiterra(1'b0),
        .clkb(clk), .rstb(1'b0), .enb(1'b1), .regceb(1'b1), .addrb(out_raddr), .doutb(out_rdata),
        .sbiterrb(unused_out_err_s), .dbiterrb(unused_out_err_d)
    );

    // clk_25 -> clk_dp counters
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(16))
        u_x_w   (.src_clk(clk), .src_in_bin(w25),   .dest_clk(clk_dp), .dest_out_bin(w_dp));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4))
        u_x_clr (.src_clk(clk), .src_in_bin(clr25), .dest_clk(clk_dp), .dest_out_bin(clr_dp));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4))
        u_x_run (.src_clk(clk), .src_in_bin(run25), .dest_clk(clk_dp), .dest_out_bin(run_dp));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(16))
        u_x_pop (.src_clk(clk), .src_in_bin(pop25), .dest_clk(clk_dp), .dest_out_bin(pop_dp));

    // clk_dp -> clk_25 counters
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32))
        u_x_prod  (.src_clk(clk_dp), .src_in_bin(prod_dp),  .dest_clk(clk), .dest_out_bin(prod_seen));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32))
        u_x_sat   (.src_clk(clk_dp), .src_in_bin(sat_dp),   .dest_clk(clk), .dest_out_bin(sat_seen));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(16))
        u_x_cons  (.src_clk(clk_dp), .src_in_bin(cons_dp),  .dest_clk(clk), .dest_out_bin(cons_seen));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4))
        u_x_rdone (.src_clk(clk_dp), .src_in_bin(rdone_dp), .dest_clk(clk), .dest_out_bin(rdone_seen));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4))
        u_x_ack   (.src_clk(clk_dp), .src_in_bin(ack_dp),   .dest_clk(clk), .dest_out_bin(ack_seen));
endmodule
