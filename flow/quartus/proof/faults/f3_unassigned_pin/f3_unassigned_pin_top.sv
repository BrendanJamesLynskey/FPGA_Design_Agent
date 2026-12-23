// f3_unassigned_pin_top.sv: brief 351 seeded fault 3. de10_t1_gray_stepper_top with one extra output, DEBUG_OUT, that is not a pin of
// the DE10-Lite, so the project generator leaves it without a location. Expected: the fitter places it on a pin of its choosing and
// the pins_assigned gate fails.
module f3_unassigned_pin_top #(
    parameter logic [31:0] BUILD_STAMP = 32'h0
) (
    input  logic       MAX10_CLK1_50,
    input  logic [1:0] KEY,
    input  logic [9:0] SW,
    output logic [9:0] LEDR,
    inout  wire  [1:0] ARDUINO_IO,
    output logic       DEBUG_OUT      // seeded fault 3: not a pin of the board
);
    logic [15:0] led;
    logic        tx;
    t1_gray_stepper_top #(
        .CLKS_PER_BIT(434), .TIMEOUT_CYCLES(50_000), .DEBOUNCE_CYCLES(500_000), .TICK_CYCLES(50_000), .BUILD_STAMP(BUILD_STAMP)
    ) u_t (
        .CLK100MHZ(MAX10_CLK1_50), .CPU_RESETN(KEY[0]), .BTNU(~KEY[1]), .SW({SW[9], 5'b0, SW}),
        .LED(led), .UART_TXD_IN(ARDUINO_IO[0]), .UART_RXD_OUT(tx));
    assign LEDR = led[9:0];
    assign DEBUG_OUT = led[10];
    assign ARDUINO_IO[0] = 1'bz;
    assign ARDUINO_IO[1] = tx;
endmodule
