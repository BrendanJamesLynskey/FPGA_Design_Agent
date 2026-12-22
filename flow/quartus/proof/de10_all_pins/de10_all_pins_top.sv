// de10_all_pins_top.sv: brief 351 bank-reading build. Every pin in boards/de10_lite/pins.yaml is a port, so the fitter's pin report
// (<top>.pin) gives each pin's I/O bank. Not a proof design (its I/O is not constrained for timing); the header pins are left as
// inputs (tri-stated), nothing is driven on them.
module de10_all_pins_top (
    input  logic        MAX10_CLK1_50,
    input  logic        MAX10_CLK2_50,
    input  logic        ADC_CLK_10,
    input  logic [1:0]  KEY,
    input  logic [9:0]  SW,
    output logic [9:0]  LEDR,
    output logic [7:0]  HEX0, HEX1, HEX2, HEX3, HEX4, HEX5,
    inout  wire  [35:0] GPIO,
    inout  wire  [15:0] ARDUINO_IO,
    inout  wire         ARDUINO_RESET_N
);
    logic [9:0] a, b, c;
    always_ff @(posedge MAX10_CLK1_50) a <= SW ^ {8'h00, KEY};
    always_ff @(posedge MAX10_CLK2_50) b <= GPIO[9:0] ^ ARDUINO_IO[9:0];
    always_ff @(posedge ADC_CLK_10)    c <= {GPIO[35:30], ARDUINO_IO[15:12]} ^ {9'h000, ARDUINO_RESET_N};
    assign LEDR = a ^ b ^ c;
    assign HEX0 = {GPIO[17:10]};
    assign HEX1 = {GPIO[25:18]};
    assign HEX2 = {GPIO[29:26], ARDUINO_IO[11:10], 2'b11};
    assign HEX3 = a[7:0];
    assign HEX4 = b[7:0];
    assign HEX5 = c[7:0];
    assign GPIO = 'z;
    assign ARDUINO_IO = 'z;
    assign ARDUINO_RESET_N = 1'bz;
endmodule
