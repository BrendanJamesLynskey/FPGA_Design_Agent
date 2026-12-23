// p2_bram_rom_top: JTAG register bus + power-up reset generator + register core.
module p2_bram_rom_top (
    input  logic       clk,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // Power-up reset: rst high for 16 clocks after configuration (reset model reprogram).
    logic [4:0] rst_cnt = 5'd0;
    logic       rst     = 1'b1;
    always_ff @(posedge clk) begin
        if (!rst_cnt[4]) rst_cnt <= rst_cnt + 5'd1;
        rst <= !rst_cnt[4];
    end

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_bus (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p2_bram_rom_core u_core (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable)
    );
endmodule
