// p2_bram_rom_top: thin top. jtag_bus + power-on reset counter + p2_bram_rom_core.
module p2_bram_rom_top (
    input  logic       clk,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // Power-on reset: rst (active high) is held for 8 clocks after configuration.
    logic [3:0] por_cnt = 4'd0;
    logic       rst = 1'b1;
    always_ff @(posedge clk) begin
        if (por_cnt[3]) begin
            rst <= 1'b0;
        end else begin
            por_cnt <= por_cnt + 4'd1;
        end
    end

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag_bus (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p2_bram_rom_core u_core (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led)
    );

    assign sfp_tx_disable = 1'b1;
endmodule
