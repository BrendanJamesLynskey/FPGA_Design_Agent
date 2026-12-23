// p2_bram_rom_top: board top. jtag_bus (BSCANE2 USER4), the power-up reset and the register core.
module p2_bram_rom_top #(
    parameter int RESET_HOLD_CYCLES = 16
) (
    input  logic       clk,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        rst;
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    por_reset #(.HOLD(RESET_HOLD_CYCLES)) u_por (.clk(clk), .rst(rst));

    jtag_bus u_jtag_bus (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p2_bram_rom_core u_core (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable)
    );
endmodule
