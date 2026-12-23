// Two-digit hexadecimal counter on two seven-segment digits (segments a..g, active low).
// Planted fault P11 (brief 346): each digit port is 7 bits wide, so the eighth bit of the digit (the point) is never driven.
module p11_two_digit (
    input  logic       clk,
    input  logic       rst,
    input  logic       step,
    output logic [6:0] seg_lo,
    output logic [6:0] seg_hi
);
    logic [7:0] count = 8'd0;

    function automatic logic [6:0] glyph(input logic [3:0] v);
        case (v)
            4'h0: glyph = 7'h40;
            4'h1: glyph = 7'h79;
            4'h2: glyph = 7'h24;
            4'h3: glyph = 7'h30;
            4'h4: glyph = 7'h19;
            4'h5: glyph = 7'h12;
            4'h6: glyph = 7'h02;
            4'h7: glyph = 7'h78;
            4'h8: glyph = 7'h00;
            4'h9: glyph = 7'h10;
            4'ha: glyph = 7'h08;
            4'hb: glyph = 7'h03;
            4'hc: glyph = 7'h46;
            4'hd: glyph = 7'h21;
            4'he: glyph = 7'h06;
            default: glyph = 7'h0e;
        endcase
    endfunction

    always_ff @(posedge clk) begin
        if (rst)       count <= 8'd0;
        else if (step) count <= count + 8'd1;
    end

    assign seg_lo = glyph(count[3:0]);
    assign seg_hi = glyph(count[7:4]);
endmodule
