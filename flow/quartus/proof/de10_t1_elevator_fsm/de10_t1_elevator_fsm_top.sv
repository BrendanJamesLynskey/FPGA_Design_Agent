// de10_t1_elevator_fsm_top.sv: brief 351 proof design. The benchmark development task t1_elevator_fsm's reference RTL (its Nexys A7
// top, unchanged) on the Terasic DE10-Lite (manual v1.7 port names). Mapping: KEY[0] -> CPU_RESETN; SW[3:0] -> SW[3:0] (the call
// switches the design reads), SW[15:4] = 0 (SW[9:4] unused); LED[9:0] -> LEDR[9:0]; UART on Arduino IO0 (receive) and IO1
// (transmit). Clock 50 MHz: the floor and door times are half the Nexys cycle counts. KEY[1] is unused.
module de10_t1_elevator_fsm_top #(
    parameter logic [31:0] BUILD_STAMP = 32'h0
) (
    input  logic       MAX10_CLK1_50,
    input  logic [1:0] KEY,
    input  logic [9:0] SW,
    output logic [9:0] LEDR,
    inout  wire  [1:0] ARDUINO_IO
);
    logic [15:0] led;
    logic        tx;
    t1_elevator_fsm_top #(
        .CLKS_PER_BIT(434), .TIMEOUT_CYCLES(50_000), .FLOOR_CYCLES(75_000_000), .DOOR_CYCLES(100_000_000), .BUILD_STAMP(BUILD_STAMP)
    ) u_t (
        .CLK100MHZ(MAX10_CLK1_50), .CPU_RESETN(KEY[0]), .SW({12'h000, SW[3:0]}),
        .LED(led), .UART_TXD_IN(ARDUINO_IO[0]), .UART_RXD_OUT(tx));
    assign LEDR = led[9:0];
    assign ARDUINO_IO[0] = 1'bz;
    assign ARDUINO_IO[1] = tx;
endmodule
