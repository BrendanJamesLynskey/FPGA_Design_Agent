// p1_clkmeter_top: GT reference clock buffer, power-on reset, jtag_bus and the register core.
module p1_clkmeter_top (
    input  logic       clk_ref_p,
    input  logic       clk_ref_n,
    input  logic       clk_c3,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    localparam int POR_CYCLES = 16;

    logic clk;
    logic ref_odiv2;
    logic unused_ref_o;

    // MGTREFCLK0 through the GT reference buffer; ODIV2 (undivided) to a BUFG_GT. No GT channel.
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_ibufds (
        .I(clk_ref_p), .IB(clk_ref_n), .CEB(1'b0), .O(unused_ref_o), .ODIV2(ref_odiv2));

    BUFG_GT u_bufg (
        .I(ref_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .O(clk));

    // Power-on reset: active high for POR_CYCLES clk cycles after configuration.
    logic [4:0] por_cnt = 5'd0;
    logic       rst     = 1'b1;
    always_ff @(posedge clk) begin
        if (por_cnt < 5'(POR_CYCLES)) por_cnt <= por_cnt + 5'd1;
        rst <= (por_cnt < 5'(POR_CYCLES - 1));
    end

    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    jtag_bus u_jtag (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p1_clkmeter_core u_core (
        .clk(clk), .rst(rst), .clk_c3(clk_c3),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
