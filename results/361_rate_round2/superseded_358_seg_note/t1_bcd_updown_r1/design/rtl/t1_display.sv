// Four-digit multiplexed seven-segment scan, AN[7:4] always off, active-low outputs.
// Each digit is lit for 2^REFRESH_BITS clocks; AN[0] is the units digit.
// Leading zeros: the digit stays selected but its segments are blank (matches model.py).
module t1_display #(
    parameter int REFRESH_BITS = 17
) (
    input  logic        clk,
    input  logic        rst,
    input  logic [15:0] bcd,
    output logic [7:0]  an,
    output logic [7:0]  seg
);
    logic [REFRESH_BITS+1:0] scan;
    always_ff @(posedge clk) begin
        if (rst) scan <= '0;
        else     scan <= scan + 1'b1;
    end

    wire [1:0] d = scan[REFRESH_BITS +: 2];

    logic [3:0] digit;
    logic       show;
    logic [6:0] pat;

    always_comb begin
        case (d)
            2'd0:    begin digit = bcd[3:0];   show = 1'b1;                  end
            2'd1:    begin digit = bcd[7:4];   show = (bcd[15:4] != 12'd0);  end
            2'd2:    begin digit = bcd[11:8];  show = (bcd[15:8] != 8'd0);   end
            default: begin digit = bcd[15:12]; show = (bcd[15:12] != 4'd0);  end
        endcase
        case (digit)
            4'd0:    pat = 7'h3F;
            4'd1:    pat = 7'h06;
            4'd2:    pat = 7'h5B;
            4'd3:    pat = 7'h4F;
            4'd4:    pat = 7'h66;
            4'd5:    pat = 7'h6D;
            4'd6:    pat = 7'h7D;
            4'd7:    pat = 7'h07;
            4'd8:    pat = 7'h7F;
            4'd9:    pat = 7'h6F;
            default: pat = 7'h00;
        endcase
        seg = show ? {1'b1, ~pat} : 8'hFF;
        an  = ~(8'd1 << d);
    end
endmodule
