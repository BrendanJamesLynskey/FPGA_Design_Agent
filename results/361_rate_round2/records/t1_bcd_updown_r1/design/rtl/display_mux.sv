// display_mux: scans AN[3:0], each digit lit 2^REFRESH_BITS clocks; leading zeros
// blanked (a zero count shows a single 0 on AN[0]); AN[7:4] always off.
// Outputs are registered (one clock after the scan counter).
// `restart` (a shell write of COUNT) puts the scan counter back to its start phase, so
// the digit slots after a write sit at a fixed distance from the write.
module display_mux #(
    parameter int REFRESH_BITS = 17
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        restart,
    input  logic [15:0] bcd,
    output logic [7:0]  an,     // active low
    output logic [6:0]  seg_n,  // {CG..CA}, active low
    output logic        dp_n
);
    localparam logic [REFRESH_BITS+1:0] PHASE0 = (REFRESH_BITS+2)'(0);

    logic [REFRESH_BITS+1:0] refresh;
    logic [1:0]              sel;
    logic [3:0]              dig;
    logic                    lit;
    logic [6:0]              seg;

    assign sel = refresh[REFRESH_BITS +: 2];

    always_comb begin
        dig = 4'd0;
        lit = 1'b1;
        case (sel)
            2'd0: begin dig = bcd[3:0];   lit = 1'b1; end
            2'd1: begin dig = bcd[7:4];   lit = (bcd[15:4]  != 12'd0); end
            2'd2: begin dig = bcd[11:8];  lit = (bcd[15:8]  != 8'd0);  end
            default: begin dig = bcd[15:12]; lit = (bcd[15:12] != 4'd0); end
        endcase
        case (dig)
            4'd0: seg = 7'h3F;
            4'd1: seg = 7'h06;
            4'd2: seg = 7'h5B;
            4'd3: seg = 7'h4F;
            4'd4: seg = 7'h66;
            4'd5: seg = 7'h6D;
            4'd6: seg = 7'h7D;
            4'd7: seg = 7'h07;
            4'd8: seg = 7'h7F;
            4'd9: seg = 7'h6F;
            default: seg = 7'h00;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            refresh <= PHASE0;
            an      <= 8'hFF;
            seg_n   <= 7'h7F;
            dp_n    <= 1'b1;
        end else begin
            refresh <= restart ? PHASE0 : refresh + 1'b1;
            dp_n    <= 1'b1;
            if (lit) begin
                an    <= ~(8'd1 << sel);
                seg_n <= ~seg;
            end else begin
                an    <= 8'hFF;
                seg_n <= 7'h7F;
            end
        end
    end
endmodule
