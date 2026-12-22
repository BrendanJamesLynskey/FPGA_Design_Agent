// de10_scan_to_hex.sv: brief 351 proof designs. Turns a Nexys-style scanned 8-digit display (anodes and segments active low,
// one digit lit at a time) into the DE10-Lite's six directly driven digits (segment on when low, bit 7 the decimal point;
// Terasic DE10-Lite User Manual v1.7, Table 3-6). Digit k of the scan drives HEXk while its anode is low and is blank
// otherwise, so each digit is lit 1/8 of the time, as on the Nexys; scan digits 6 and 7 are not shown. Combinational from the
// scanner's registered outputs.
module de10_scan_to_hex (
    input  logic [7:0] an,      // active low, digit k selected when an[k] == 0
    input  logic [6:0] seg_n,   // {g, f, e, d, c, b, a}, active low
    input  logic       dp_n,    // active low
    output logic [7:0] HEX0, HEX1, HEX2, HEX3, HEX4, HEX5
);
    function automatic logic [7:0] digit(input logic sel_n, input logic [6:0] s, input logic dp);
        return sel_n ? 8'hFF : {dp, s};
    endfunction
    assign HEX0 = digit(an[0], seg_n, dp_n);
    assign HEX1 = digit(an[1], seg_n, dp_n);
    assign HEX2 = digit(an[2], seg_n, dp_n);
    assign HEX3 = digit(an[3], seg_n, dp_n);
    assign HEX4 = digit(an[4], seg_n, dp_n);
    assign HEX5 = digit(an[5], seg_n, dp_n);
endmodule
