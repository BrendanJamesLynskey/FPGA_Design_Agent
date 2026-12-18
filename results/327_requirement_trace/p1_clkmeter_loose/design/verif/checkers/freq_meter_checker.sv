// Port-only checker for the freq_meter register core (bound by freq_meter_bind.sv).
`include "v_macros.svh"

module freq_meter_checker (
    input logic        clk,
    input logic        rst,
    input logic        h_we,
    input logic        h_re,
    input logic [11:0] h_addr,
    input logic [31:0] h_wdata,
    input logic [31:0] h_rdata,
    input logic [1:0]  led
);
    logic seen_rst = 1'b0;
    logic past_ok  = 1'b0;
    always @(posedge clk) begin
        if (rst) seen_rst <= 1'b1;
        past_ok <= 1'b1;
    end

    // LED_EN resets to 0, so both LEDs are off just after reset
    `V_RST(A_led_off_after_reset, led == 2'b00) // req: REQ-14, REQ-15

    `V_COVER(C_bus_write, h_we)                                  // req: REQ-03
    `V_COVER(C_bus_read, h_re)                                   // req: REQ-21
    `V_COVER(C_unmapped_read, h_re && (h_addr[11:2] > 10'd9))    // req: REQ-19
    `V_COVER(C_unmapped_write, h_we && (h_addr[11:2] > 10'd9))   // req: REQ-20
    `V_COVER(C_led0_on, led[0])                                  // req: REQ-16
    `V_COVER(C_led1_on, led[1])                                  // req: REQ-17
endmodule
