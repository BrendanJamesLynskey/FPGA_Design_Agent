// de10_t1_pattern_sequencer_top.sv: brief 351 proof design. The benchmark development task t1_pattern_sequencer's reference RTL (its
// Nexys A7 top, unchanged) on the Terasic DE10-Lite (manual v1.7 port names). Mapping: KEY[0] -> CPU_RESETN; KEY[1] (active low) ->
// BTNC; LED[9:0] -> LEDR[9:0] (LED[15:10] not shown); UART on Arduino IO0 (receive) and IO1 (transmit). Clock 50 MHz: cycle counts are
// half the Nexys values.
module de10_t1_pattern_sequencer_top #(
    parameter logic [31:0] BUILD_STAMP = 32'h0
) (
    input  logic       MAX10_CLK1_50,
    input  logic [1:0] KEY,
    output logic [9:0] LEDR,
    inout  wire  [1:0] ARDUINO_IO
);
    logic [15:0] led;
    logic        tx;
    t1_pattern_sequencer_top #(
        .CLKS_PER_BIT(434), .TIMEOUT_CYCLES(50_000), .DEBOUNCE_CYCLES(500_000), .TICK_CYCLES(50_000), .BUILD_STAMP(BUILD_STAMP)
    ) u_t (
        .CLK100MHZ(MAX10_CLK1_50), .CPU_RESETN(KEY[0]), .BTNC(~KEY[1]),
        .LED(led), .UART_TXD_IN(ARDUINO_IO[0]), .UART_RXD_OUT(tx));
    assign LEDR = led[9:0];
    assign ARDUINO_IO[0] = 1'bz;
    assign ARDUINO_IO[1] = tx;
endmodule
