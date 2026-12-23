// Board top: JTAG register bus, power-on reset, GT reference clock buffer (clock B) and the core.
module p6_glitchfree_mux_top #(
    parameter int B_DIV = 1,
    parameter int GATE_LEN_DEFAULT = 25000000,
    parameter int GATE_LEN_MIN = 1000,
    parameter int DESIGN_ID = 546701313,
    parameter int RST_HOLD_CYCLES = 16
) (
    input  logic       clk_c3,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic       sfp_tx_disable,
    output logic [1:0] led
);
    logic        rst;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;
    logic [31:0] build_id;
    logic        refclk_o_unused, refclk_odiv2, clk_b;
    logic        usr_cfgclk_unused, usr_valid_unused;

    p6_rst_gen #(.HOLD(RST_HOLD_CYCLES)) u_rst (.clk(clk_c3), .rst(rst));

    jtag_bus u_jtag (
        .clk(clk_c3), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_rdata(h_rdata));

    // Clock B: MGTREFCLK0 through IBUFDS_GTE4; ODIV2 (= the reference, divide 1) to a BUFG_GT.
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_refbuf (
        .O(refclk_o_unused), .ODIV2(refclk_odiv2), .CEB(1'b0), .I(gt_refclk_p), .IB(gt_refclk_n));
    BUFG_GT u_bufg_gt (
        .O(clk_b), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0),
        .DIV(3'(B_DIV - 1)), .I(refclk_odiv2));

    USR_ACCESSE2 u_usr (.CFGCLK(usr_cfgclk_unused), .DATA(build_id), .DATAVALID(usr_valid_unused));

    p6_glitchfree_mux_core #(
        .B_DIV(B_DIV), .GATE_LEN_DEFAULT(GATE_LEN_DEFAULT), .GATE_LEN_MIN(GATE_LEN_MIN),
        .DESIGN_ID(DESIGN_ID)) u_core (
        .clk(clk_c3), .rst(rst), .gt_refclk(clk_b),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .build_id(build_id), .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
