// Binary to BCD (0..9999) and 4-digit multiplexed 7-segment driver, active-low outputs.
module bcd_display #(
    parameter int REFRESH_BITS = 17
) (
    input  logic        clk,
    input  logic [13:0] count,
    output logic [15:0] bcd,      // [3:0] units .. [15:12] thousands (registered, 3 clocks after count)
    output logic [6:0]  seg_n,    // {a,b,c,d,e,f,g}, active low
    output logic [3:0]  an_n      // digit anodes, active low
);
    // The scan counter is free-running from configuration and has no reset: its phase is not
    // observable state (the scan period and dwell are what the spec fixes). Reading chosen:
    // the scan phase after power-up is unspecified; it powers up 20 clocks into the first slot.
    logic [REFRESH_BITS+1:0] refresh = (REFRESH_BITS+2)'(20);
    logic [1:0]              sel;
    logic [3:0]              digit;
    logic                    lit;
    logic [6:0]              seg;

    assign sel = refresh[REFRESH_BITS+1 -: 2];

    // Three-stage conversion pipeline (timing): thousands, then hundreds, then tens/units.
    // The display and shell see the digits 3 clocks after a count change; the scan period
    // (2^REFRESH_BITS clocks per digit) and the shell read latency make this unobservable.
    logic [3:0]  p1_q3, p2_q3, p2_q2;
    logic [9:0]  p1_r3;
    logic [6:0]  p2_r2;
    logic [3:0]  q3, q2, q1, q0;

    always_ff @(posedge clk) begin
        p1_q3 <= 4'(count / 14'd1000);
        p1_r3 <= 10'(count % 14'd1000);
        p2_q3 <= p1_q3;
        p2_q2 <= 4'(p1_r3 / 10'd100);
        p2_r2 <= 7'(p1_r3 % 10'd100);
        q3    <= p2_q3;
        q2    <= p2_q2;
        q1    <= 4'(p2_r2 / 7'd10);
        q0    <= 4'(p2_r2 % 7'd10);
    end

    assign bcd = {q3, q2, q1, q0};

    always_comb begin
        case (sel)
            2'd0:    digit = q0;
            2'd1:    digit = q1;
            2'd2:    digit = q2;
            default: digit = q3;
        endcase
        case (sel)
            2'd0:    lit = 1'b1;               // zero shows a single 0 on digit 0
            2'd1:    lit = (count >= 14'd10);
            2'd2:    lit = (count >= 14'd100);
            default: lit = (count >= 14'd1000);
        endcase
        case (digit)
            4'd0:    seg = 7'b1111110;
            4'd1:    seg = 7'b0110000;
            4'd2:    seg = 7'b1101101;
            4'd3:    seg = 7'b1111001;
            4'd4:    seg = 7'b0110011;
            4'd5:    seg = 7'b1011011;
            4'd6:    seg = 7'b1011111;
            4'd7:    seg = 7'b1110000;
            4'd8:    seg = 7'b1111111;
            4'd9:    seg = 7'b1111011;
            default: seg = 7'b0000000;
        endcase
    end

    always_ff @(posedge clk) refresh <= refresh + 1'b1;

    assign seg_n = lit ? ~seg : 7'b1111111;
    always_comb begin
        an_n = 4'hF;
        if (lit) an_n[sel] = 1'b0;
    end
endmodule
