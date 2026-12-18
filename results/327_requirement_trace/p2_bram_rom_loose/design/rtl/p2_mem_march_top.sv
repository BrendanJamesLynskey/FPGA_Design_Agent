// Board top: power-on reset, JTAG register bus, register core, constant SFP tx disable.
module p2_mem_march_top (
    input  logic       clk,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        rst;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    por_reset #(.HOLD(8)) u_por (.clk(clk), .rst(rst));

    jtag_bus u_jtag (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p2_mem_march_core u_core (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led)
    );

    assign sfp_tx_disable = 1'b1;
endmodule
