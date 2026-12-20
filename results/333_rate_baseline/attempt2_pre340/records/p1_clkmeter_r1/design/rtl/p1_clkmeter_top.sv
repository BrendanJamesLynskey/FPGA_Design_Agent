// Board top: GT reference clock buffer, power-on reset, jtag_bus and the register core.
module p1_clkmeter_top (
    input  logic       ref_clk_p,
    input  logic       ref_clk_n,
    input  logic       c3_clk,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        gt_o;
    logic        gt_odiv2;
    logic        ref_clk;
    logic        rst;
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;
    logic        unused_gt;

    // 156.25 MHz MGTREFCLK0 through the GT reference buffer (ODIV2) and BUFG_GT; no GT channel.
    IBUFDS_GTE4 u_refbuf (.I(ref_clk_p), .IB(ref_clk_n), .CEB(1'b0), .O(gt_o), .ODIV2(gt_odiv2));
    BUFG_GT u_refbufg (.I(gt_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0),
                       .DIV(3'b000), .O(ref_clk));
    assign unused_gt = &{1'b0, gt_o};

    p1_por #(.HOLD(16)) u_por (.clk(ref_clk), .rst(rst));

    jtag_bus u_bus (.clk(ref_clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                    .h_wdata(h_wdata), .h_rdata(h_rdata));

    p1_clkmeter_core u_core (.clk(ref_clk), .rst(rst), .c3_clk(c3_clk), .h_we(h_we), .h_re(h_re),
                             .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led),
                             .sfp_tx_disable(sfp_tx_disable));
endmodule
