// Clock multiplexer: BUFGCTRL between clk (clock A, C3) and clk_b (GT reference clock), the muxed
// domain it clocks, and the crossings of that domain back to clk.
// req_a / req_b are clk-domain flops from the switch FSM and are never both 1 (old clock is dropped
// and seen off before the new one is requested). Only clk_b has a register here (en_b).
// a_on / b_on: the request level sampled by the muxed clock and returned to clk. A level is
// sampled only by edges of the selected clock, so it reads 1 only once that clock drives mux_clk.
// cnt_c3 / errs_c3: muxed counter low 32 bits and MUX_ERRS in the clk domain (xpm_cdc_gray).
module mux_ctrl (
    input  logic        clk,
    input  logic        clk_b,
    input  logic        req_a,
    input  logic        req_b,
    output logic        a_on,
    output logic        b_on,
    output logic        b_ack,
    output logic [31:0] cnt_c3,
    output logic [31:0] errs_c3
);
    logic        mux_clk;
    logic        req_b_g;
    logic        en_b = 1'b0;
    logic        a_m, b_m;
    logic [31:0] mux_cnt_lo, mux_errs;

    // clock B select request (level) into the GT reference clock domain
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_req_b (
        .src_clk(clk), .src_in(req_b), .dest_clk(clk_b), .dest_out(req_b_g));
    always_ff @(posedge clk_b) en_b <= req_b_g;
    // clock B granted (level) back to clk
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_b_ack (
        .src_clk(clk_b), .src_in(en_b), .dest_clk(clk), .dest_out(b_ack));

    BUFGCTRL u_bufgctrl (.I0(clk), .I1(clk_b), .S0(req_a), .S1(en_b), .CE0(1'b1), .CE1(1'b1), .IGNORE0(1'b0), .IGNORE1(1'b0), .O(mux_clk));

    // muxed domain: counter, Gray twin and checks
    p6_mux_domain u_dom (.clk(mux_clk), .cnt_lo(mux_cnt_lo), .errs(mux_errs));

    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_cnt_x (
        .src_clk(mux_clk), .src_in_bin(mux_cnt_lo), .dest_clk(clk), .dest_out_bin(cnt_c3));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_err_x (
        .src_clk(mux_clk), .src_in_bin(mux_errs), .dest_clk(clk), .dest_out_bin(errs_c3));

    // what the muxed clock sees, returned to clk (ACTIVE_SEL evidence)
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_a_m (
        .src_clk(clk), .src_in(req_a), .dest_clk(mux_clk), .dest_out(a_m));
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_b_m (
        .src_clk(clk), .src_in(req_b), .dest_clk(mux_clk), .dest_out(b_m));
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_a_on (
        .src_clk(mux_clk), .src_in(a_m), .dest_clk(clk), .dest_out(a_on));
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_b_on (
        .src_clk(mux_clk), .src_in(b_m), .dest_clk(clk), .dest_out(b_on));
endmodule
