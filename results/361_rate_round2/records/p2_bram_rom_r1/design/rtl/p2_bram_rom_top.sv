// Board top: power-on reset generator, the supplied JTAG register bus and the register core.
module p2_bram_rom_top (
    input  logic       clk,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // Power-on reset: rst is high for 16 clocks after configuration (initial value, no pin).
    logic [4:0] por_cnt = 5'd0;
    always_ff @(posedge clk) begin
        if (!por_cnt[4]) por_cnt <= por_cnt + 5'd1;
    end
    logic rst;
    assign rst = !por_cnt[4];

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus jtag_bus (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p2_bram_rom_core u_core (
        .clk(clk),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable)
    );
endmodule
