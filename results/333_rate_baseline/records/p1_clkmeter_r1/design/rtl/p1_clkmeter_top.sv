// p1_clkmeter_top: reference clock buffer, power-on reset, jtag_bus and the register core.
module p1_clkmeter_top #(
    parameter int POR_CYCLES = 16
) (
    input  logic       refclk_p,
    input  logic       refclk_n,
    input  logic       clk25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk;
    logic refclk_o;
    logic unused_odiv2;

    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_refclk (
        .I(refclk_p), .IB(refclk_n), .CEB(1'b0), .O(refclk_o), .ODIV2(unused_odiv2));
    BUFG_GT u_bufg (
        .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .I(refclk_o), .O(clk));

    // Power-on reset: every reset is a reconfiguration, so the counter starts from its initial value.
    logic [7:0] por_cnt = 8'd0;
    logic       rst     = 1'b1;
    always_ff @(posedge clk) begin
        if (por_cnt != 8'(POR_CYCLES)) por_cnt <= por_cnt + 8'd1;
        rst <= (por_cnt != 8'(POR_CYCLES));
    end

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p1_clkmeter_core u_core (
        .clk(clk), .clk25(clk25), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
