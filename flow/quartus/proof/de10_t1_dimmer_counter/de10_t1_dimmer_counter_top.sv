// de10_t1_dimmer_counter_top.sv: brief 351 proof design. designs/t1_dimmer_counter (the Nexys A7 top, unchanged) on the Terasic
// DE10-Lite. Port names are the DE10-Lite user manual's (v1.7, Tables 3-2 to 3-8). The board has 2 keys, 10 switches, 10 LEDs and six
// directly driven digits, so the Nexys inputs are mapped as follows (a port limitation of this proof, not of the design):
//   KEY[0] -> CPU_RESETN (both active low); KEY[1] (active low) -> BTNU; SW[9] -> BTND; SW[8] -> BTNC; SW[7:0] -> SW[7:0], SW[15:8] = 0;
//   LED[9:0] -> LEDR[9:0] (LED[15:10] not shown); the 8-digit scan drives HEX0..HEX5 (de10_scan_to_hex); the test shell's UART on
//   Arduino IO0 (FPGA receive; the Arduino's RXD) and IO1 (FPGA transmit).
// Clock 50 MHz (MAX10_CLK1_50), so the cycle-count parameters are half the Nexys's 100 MHz values.
module de10_t1_dimmer_counter_top #(
    parameter logic [31:0] BUILD_STAMP = 32'h0
) (
    input  logic       MAX10_CLK1_50,
    input  logic [1:0] KEY,
    input  logic [9:0] SW,
    output logic [9:0] LEDR,
    output logic [7:0] HEX0, HEX1, HEX2, HEX3, HEX4, HEX5,
    inout  wire  [1:0] ARDUINO_IO
);
    logic [15:0] led;
    logic [7:0]  an;
    logic        ca, cb, cc, cd, ce, cf, cg, dp, tx;

    t1_dimmer_counter_top #(
        .CLKS_PER_BIT(434), .TIMEOUT_CYCLES(50_000), .DEBOUNCE_CYCLES(500_000), .PWM_PRESCALE(4), .REFRESH_BITS(16),
        .BUILD_STAMP(BUILD_STAMP)
    ) u_t1 (
        .CLK100MHZ(MAX10_CLK1_50), .CPU_RESETN(KEY[0]),
        .BTNU(~KEY[1]), .BTND(SW[9]), .BTNC(SW[8]), .SW({8'h00, SW[7:0]}),
        .LED(led), .CA(ca), .CB(cb), .CC(cc), .CD(cd), .CE(ce), .CF(cf), .CG(cg), .DP(dp), .AN(an),
        .UART_TXD_IN(ARDUINO_IO[0]), .UART_RXD_OUT(tx));

    assign LEDR = led[9:0];
    de10_scan_to_hex u_hex (.an(an), .seg_n({cg, cf, ce, cd, cc, cb, ca}), .dp_n(dp),
                            .HEX0(HEX0), .HEX1(HEX1), .HEX2(HEX2), .HEX3(HEX3), .HEX4(HEX4), .HEX5(HEX5));
    assign ARDUINO_IO[0] = 1'bz;     // input
    assign ARDUINO_IO[1] = tx;
endmodule
