// display_mux: multiplexed 7-segment display. Digit AN[0] shows ROLL (1..6), AN[7:1] stay off.
// Each of the 8 digit slots is lit for 2^REFRESH_BITS clocks; ROLL = 0 keeps everything dark.
module display_mux #(
    parameter int REFRESH_BITS = 17
) (
    input  logic       clk,
    input  logic       rst,
    input  logic [2:0] roll,
    output logic [7:0] an,     // active low
    output logic [6:0] seg     // CA..CG, active low
);
    logic [REFRESH_BITS+2:0] cnt;
    logic                    lit;
    logic [6:0]              pat;   // 1 = segment lit, bit 6 = a ... bit 0 = g

    assign lit = (cnt[REFRESH_BITS+2:REFRESH_BITS] == 3'd0) && (roll >= 3'd1) && (roll <= 3'd6);

    always_comb begin
        case (roll)
            3'd1:    pat = 7'b0110000;
            3'd2:    pat = 7'b1101101;
            3'd3:    pat = 7'b1111001;
            3'd4:    pat = 7'b0110011;
            3'd5:    pat = 7'b1011011;
            3'd6:    pat = 7'b1011111;
            default: pat = 7'b0000000;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            cnt <= '0;
            an  <= 8'hFF;
            seg <= 7'h7F;
        end else begin
            cnt <= cnt + 1'b1;
            an  <= lit ? 8'hFE : 8'hFF;
            seg <= lit ? ~pat : 7'h7F;
        end
    end
endmodule
