// Port-only checker for the UART side of t2_i2c_cmd_master_top (the I2C lines are inout and checked in the cocotb bench).
`include "v_macros.svh"
module i2c_checker (
    input wire clk,
    input wire rst,
    input wire uart_rx_in,
    input wire uart_tx_out
);
    reg seen_rst = 1'b0;
    reg past_ok = 1'b0;
    always @(posedge clk) begin
        past_ok <= 1'b1;
        if (rst) seen_rst <= 1'b1;
    end

    // UART output idles high in the clock after reset
    `V_RST(A_uart_idle_after_reset, uart_tx_out) // req: REQ-24, REQ-25
    // the shell transmits a response
    `V_COVER(C_uart_tx_active, !uart_tx_out) // req: REQ-02
    // the shell receives a request
    `V_COVER(C_uart_rx_active, !uart_rx_in) // req: REQ-02
endmodule
