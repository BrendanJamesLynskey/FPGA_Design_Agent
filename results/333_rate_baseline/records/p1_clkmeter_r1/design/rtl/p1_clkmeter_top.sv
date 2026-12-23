// p1_clkmeter_top: board top. GT reference clock buffer, power-on reset generator, jtag_bus, core.
module p1_clkmeter_top (
    input  logic       clk_ref_p,
    input  logic       clk_ref_n,
    input  logic       clk_c3,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    localparam int RST_HOLD_CYCLES = 16;

    // GT reference clock: IBUFDS_GTE4 then BUFG_GT (no GT channel). ODIV2 = O frequency with HROW_CK_SEL 00.
    logic refclk_o_unused, refclk_odiv2, clk;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_refclk (
        .I(clk_ref_p), .IB(clk_ref_n), .CEB(1'b0), .O(refclk_o_unused), .ODIV2(refclk_odiv2));
    BUFG_GT u_bufg (.CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .I(refclk_odiv2), .O(clk));

    // Power-on reset: initial value of the counter holds rst (active high) for RST_HOLD_CYCLES clk clocks.
    logic [4:0] rst_cnt = 5'd0;
    logic       rst;
    always_ff @(posedge clk) begin
        if (rst_cnt != RST_HOLD_CYCLES[4:0]) rst_cnt <= rst_cnt + 5'd1;
    end
    assign rst = (rst_cnt != RST_HOLD_CYCLES[4:0]);

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_bus (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p1_clkmeter_core u_core (
        .clk(clk), .clk_c3(clk_c3), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
