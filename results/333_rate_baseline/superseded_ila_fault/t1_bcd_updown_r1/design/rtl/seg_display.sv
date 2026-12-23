// Scan AN[3:0] one digit at a time (2^REFRESH_BITS clocks each), blank leading zeros, decode to segments.
module seg_display #(
    parameter int REFRESH_BITS = 16
) (
    input  logic        clk,
    input  logic        rst,        // synchronous, active high
    input  logic [15:0] bcd,
    output logic [7:0]  an,         // active low
    output logic [6:0]  seg_n       // {g,f,e,d,c,b,a}, active low
);
    logic [REFRESH_BITS+1:0] scan;
    logic [1:0]  sel;
    logic [3:0]  dig;
    logic        blank;
    logic [6:0]  seg;

    assign sel = scan[REFRESH_BITS+1:REFRESH_BITS];

    always_comb begin
        dig   = bcd[3:0];
        blank = 1'b0;
        case (sel)
            2'd0: begin dig = bcd[3:0];   blank = 1'b0; end
            2'd1: begin dig = bcd[7:4];   blank = (bcd[15:4] == 12'd0); end
            2'd2: begin dig = bcd[11:8];  blank = (bcd[15:8] == 8'd0); end
            default: begin dig = bcd[15:12]; blank = (bcd[15:12] == 4'd0); end
        endcase
    end

    always_comb begin
        case (dig)
            4'd0:    seg = 7'h3F;
            4'd1:    seg = 7'h06;
            4'd2:    seg = 7'h5B;
            4'd3:    seg = 7'h4F;
            4'd4:    seg = 7'h66;
            4'd5:    seg = 7'h6D;
            4'd6:    seg = 7'h7D;
            4'd7:    seg = 7'h07;
            4'd8:    seg = 7'h7F;
            4'd9:    seg = 7'h6F;
            default: seg = 7'h00;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            scan  <= '0;
            an    <= 8'hFE;     // digit 0 selected with segments off: always exactly one digit enabled
            seg_n <= 7'h7F;
        end else begin
            scan  <= scan + 1'b1;
            an    <= {4'hF, ~(4'b0001 << sel)};
            seg_n <= blank ? 7'h7F : ~seg;
        end
    end
endmodule
