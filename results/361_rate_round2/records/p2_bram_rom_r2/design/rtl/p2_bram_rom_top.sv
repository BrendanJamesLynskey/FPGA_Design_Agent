// Board top: reset generator, jtag_bus (supplied) and the register core.
module p2_bram_rom_top #(
    parameter int RESET_CYCLES = 8
) (
    input  logic       clk,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // Power-up reset: active high for RESET_CYCLES clocks after configuration (power-up values, no reset pin).
    logic [3:0] rst_cnt = 4'd0;
    logic       rst     = 1'b1;
    always_ff @(posedge clk) begin
        if (rst_cnt == 4'(RESET_CYCLES)) rst <= 1'b0;
        else rst_cnt <= rst_cnt + 4'd1;
    end

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata),
                     .h_rdata(h_rdata));

    p2_bram_rom_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata),
                             .h_rdata(h_rdata), .led(led));

    assign sfp_tx_disable = 1'b1;
endmodule
