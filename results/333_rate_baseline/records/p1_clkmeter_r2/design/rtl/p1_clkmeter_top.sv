// p1_clkmeter_top: thin board top. IBUFDS_GTE4 + BUFG_GT give refclk (bus clock, gate ruler); BUFG for C3;
// a 16-cycle power-up counter makes rst (reset model reprogram, no reset pin); jtag_bus and the core.
module p1_clkmeter_top #(
    parameter int unsigned RST_HOLD_CYCLES = 16,
    parameter int unsigned LED0_HALF_PERIOD_CYCLES = 12500000,
    parameter int unsigned LED1_HALF_PERIOD_CYCLES = 78125000
) (
    input  logic        sfp_mgtrefclk0_p,
    input  logic        sfp_mgtrefclk0_n,
    input  logic        clk25_c3,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    // ---- clocks ----
    logic gt_o_unused;
    logic gt_odiv2;
    logic clk;
    logic c3clk;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_refclk_buf (
        .I(sfp_mgtrefclk0_p), .IB(sfp_mgtrefclk0_n), .CEB(1'b0), .O(gt_o_unused), .ODIV2(gt_odiv2));
    BUFG_GT u_refclk_bufg (.CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .I(gt_odiv2), .O(clk));
    BUFG u_c3_bufg (.I(clk25_c3), .O(c3clk));

    // ---- power-up reset: high for RST_HOLD_CYCLES refclk cycles after configuration ----
    logic [4:0] rst_cnt = 5'd0;
    logic       rst = 1'b1;
    always_ff @(posedge clk) begin
        if (rst_cnt == 5'(RST_HOLD_CYCLES - 1)) rst <= 1'b0;
        else rst_cnt <= rst_cnt + 5'd1;
    end

    // ---- register bus and core ----
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;
    jtag_bus u_jtag_bus (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p1_clkmeter_core #(
        .LED0_HALF_PERIOD_CYCLES(LED0_HALF_PERIOD_CYCLES),
        .LED1_HALF_PERIOD_CYCLES(LED1_HALF_PERIOD_CYCLES)
    ) u_core (
        .clk(clk), .rst(rst), .clk25_c3(c3clk),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
