// Board top: GT reference clock buffer, startup reset, jtag_bus and the register core.
module freq_meter_top (
    input  logic       clk_c3,
    input  logic       refclk_p,
    input  logic       refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk_ref_raw, clk_ref, unused_odiv2;
    IBUFDS_GTE4 u_refclk (.I(refclk_p), .IB(refclk_n), .CEB(1'b0), .O(clk_ref_raw), .ODIV2(unused_odiv2));
    BUFG u_bufg (.I(clk_ref_raw), .O(clk_ref));

    logic        rst, h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    rst_gen #(.RESET_HOLD_CYCLES(16)) u_rst (.clk(clk_ref), .rst(rst));

    jtag_bus u_bus (.clk(clk_ref), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                    .h_wdata(h_wdata), .h_rdata(h_rdata));

    freq_meter_core u_core (.clk(clk_ref), .rst(rst), .clk_c3(clk_c3), .h_we(h_we), .h_re(h_re),
                            .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led),
                            .sfp_tx_disable(sfp_tx_disable));
endmodule
