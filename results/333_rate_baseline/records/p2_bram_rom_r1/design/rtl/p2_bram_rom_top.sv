// Thin top: power-on reset generator, jtag_bus (supplied, unchanged) and the register core.
module p2_bram_rom_top #(
    parameter int POR_CYCLES = 16
) (
    input  logic       clk,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // Power-on reset: reset model "reprogram", rst is high for POR_CYCLES clocks after configuration.
    logic [7:0] por_cnt  = 8'd0;
    logic       por_done = 1'b0;
    always_ff @(posedge clk) begin
        if (!por_done) begin
            por_cnt <= por_cnt + 8'd1;
            if (por_cnt == 8'(POR_CYCLES - 1)) por_done <= 1'b1;
        end
    end
    logic rst;
    assign rst = ~por_done;

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag (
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
