// A synthetic block for measuring what clock gating and clock enables do to power (brief 266). Not a product design: a 32-bit, 64-stage
// shift register that moves one word per clock while `en` is high and holds otherwise.
//   MODE 0: free-running registers (no enable), the data still moves only because the input changes only while en is high
//   MODE 1: registers with a clock enable (CE pin)
//   MODE 2: the clock runs through a BUFGCE whose CE is the registered enable (clock gating)
// Modes 0 and 1 put the clock through a BUFG so that all three have a global clock buffer.
module pwr_demo #(parameter W = 32, parameter STAGES = 64, parameter MODE = 0) (
    input  wire         clk,
    input  wire         en,
    input  wire [W-1:0] d,
    output wire [W-1:0] q
);
    reg en_q = 1'b0;
    always @(posedge clk) en_q <= en;
    wire gclk;
    generate
        if (MODE == 2) begin : g_gate
            BUFGCE u_gate (.I(clk), .CE(en_q), .O(gclk));
        end else begin : g_free
            BUFG u_buf (.I(clk), .O(gclk));
        end
    endgenerate
    (* shreg_extract = "no" *) reg [W-1:0] sr [0:STAGES-1];   // keep the stages as flip-flops (an SRL would hide the clock load)
    integer i;
    always @(posedge gclk) begin
        if (MODE != 1 || en_q) begin
            sr[0] <= d;
            for (i = 1; i < STAGES; i = i + 1) sr[i] <= sr[i-1];
        end
    end
    assign q = sr[STAGES-1];
endmodule
