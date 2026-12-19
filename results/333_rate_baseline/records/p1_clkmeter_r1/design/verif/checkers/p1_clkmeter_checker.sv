// Port-only checker for p1_clkmeter_core.
`include "v_macros.svh"

module p1_clkmeter_checker (
    input logic        clk,
    input logic        rst,
    input logic        h_we,
    input logic        h_re,
    input logic [1:0]  led,
    input logic        sfp_tx_disable
);
    logic seen_rst = 1'b0;
    logic past_ok  = 1'b0;
    always @(posedge clk) begin
        past_ok <= 1'b1;
        if (rst) seen_rst <= 1'b1;
    end

    `V_SAME(A_sfp_tx_disable_one, 1'b1, sfp_tx_disable) // req: REQ-32
    `V_RST(A_sfp_tx_disable_after_rst, sfp_tx_disable) // req: REQ-32
    `V_COVER(C_led_on, led != 2'b00) // req: REQ-14, REQ-15
    `V_COVER(C_led1_on, led[1]) // req: REQ-15
    `V_COVER(C_led0_on, led[0]) // req: REQ-14
    `V_COVER(C_write_seen, h_we) // req: REQ-24
    `V_COVER(C_read_seen, h_re) // req: REQ-25
endmodule
