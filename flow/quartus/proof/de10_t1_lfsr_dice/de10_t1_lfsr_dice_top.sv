// de10_t1_lfsr_dice_top.sv: brief 351 proof design. The benchmark development task t1_lfsr_dice's reference RTL (its Nexys A7 top,
// unchanged) on the Terasic DE10-Lite (manual v1.7 port names). Mapping: KEY[0] -> CPU_RESETN; KEY[1] (active low) -> BTNC (roll);
// the 8-digit scan drives HEX0..HEX5 (de10_scan_to_hex); UART on Arduino IO0 (receive) and IO1 (transmit). Clock 50 MHz: cycle counts
// are half the Nexys values.
module de10_t1_lfsr_dice_top #(
    parameter logic [31:0] BUILD_STAMP = 32'h0
) (
    input  logic       MAX10_CLK1_50,
    input  logic [1:0] KEY,
    output logic [7:0] HEX0, HEX1, HEX2, HEX3, HEX4, HEX5,
    inout  wire  [1:0] ARDUINO_IO
);
    logic [7:0] an;
    logic       ca, cb, cc, cd, ce, cf, cg, dp, tx;
    t1_lfsr_dice_top #(
        .CLKS_PER_BIT(434), .TIMEOUT_CYCLES(50_000), .DEBOUNCE_CYCLES(500_000), .REFRESH_BITS(16), .BUILD_STAMP(BUILD_STAMP)
    ) u_t (
        .CLK100MHZ(MAX10_CLK1_50), .CPU_RESETN(KEY[0]), .BTNC(~KEY[1]),
        .CA(ca), .CB(cb), .CC(cc), .CD(cd), .CE(ce), .CF(cf), .CG(cg), .DP(dp), .AN(an),
        .UART_TXD_IN(ARDUINO_IO[0]), .UART_RXD_OUT(tx));
    de10_scan_to_hex u_hex (.an(an), .seg_n({cg, cf, ce, cd, cc, cb, ca}), .dp_n(dp),
                            .HEX0(HEX0), .HEX1(HEX1), .HEX2(HEX2), .HEX3(HEX3), .HEX4(HEX4), .HEX5(HEX5));
    assign ARDUINO_IO[0] = 1'bz;
    assign ARDUINO_IO[1] = tx;
endmodule
