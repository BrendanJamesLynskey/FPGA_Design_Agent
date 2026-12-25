// p1_clkmeter_top: board top. Clocks, power-on reset, jtag_bus and the register core only.
module p1_clkmeter_top #(
    parameter int unsigned GATE_LEN_DEFAULT         = 156250000,
    parameter int unsigned GATE_LEN_MIN             = 1000,
    parameter int unsigned DESIGN_ID                = 546373633,
    parameter int unsigned LED0_HALF_PERIOD_CYCLES  = 12500000,
    parameter int unsigned LED1_HALF_PERIOD_CYCLES  = 78125000,
    parameter int unsigned RST_HOLD_CYCLES          = 8
) (
    input  logic       c3_clk,
    input  logic       mgtrefclk0_p,
    input  logic       mgtrefclk0_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // ---- clocks: GT reference clock buffer (no GT channel) then BUFG_GT; C3 through BUFG ----
    logic ref_odiv2, ref_clk, c3_bufg;

    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_refbuf (
        .I(mgtrefclk0_p), .IB(mgtrefclk0_n), .CEB(1'b0), .ODIV2(ref_odiv2));
    BUFG_GT u_ref_bufg (.I(ref_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .O(ref_clk));
    BUFG u_c3_bufg (.I(c3_clk), .O(c3_bufg));

    // ---- power-on reset: held for RST_HOLD_CYCLES ref_clk cycles after configuration ----
    logic [7:0] por_cnt = 8'd0;
    logic       rst     = 1'b1;
    always_ff @(posedge ref_clk) begin
        if (por_cnt == 8'(RST_HOLD_CYCLES)) rst <= 1'b0;
        else por_cnt <= por_cnt + 8'd1;
    end

    // ---- register bus and core ----
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_bus (.clk(ref_clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                    .h_wdata(h_wdata), .h_rdata(h_rdata));

    p1_clkmeter_core #(
        .GATE_LEN_DEFAULT(GATE_LEN_DEFAULT), .GATE_LEN_MIN(GATE_LEN_MIN), .DESIGN_ID(DESIGN_ID),
        .LED0_HALF_PERIOD_CYCLES(LED0_HALF_PERIOD_CYCLES), .LED1_HALF_PERIOD_CYCLES(LED1_HALF_PERIOD_CYCLES)
    ) u_core (
        .clk(ref_clk), .rst(rst), .c3_clk(c3_bufg),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
