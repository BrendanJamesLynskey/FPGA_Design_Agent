// f47_handshake_value_top.sv: brief 471 harmless twin. a value held by a request and an acknowledge, taken into a register that feeds one more register, so the timing analyser lists its bits as possible synchronisers
module f47_handshake_value_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [7:0] LEDR
);
    logic [15:0] n = '0, hold = '0;
    logic req = 1'b0, ack = 1'b0, ack_s, req_s;
    sync2 #(.WIDTH(1)) u_ack (.clk(MAX10_CLK1_50), .rst(1'b0), .d(ack), .q(ack_s));
    sync2 #(.WIDTH(1)) u_req (.clk(MAX10_CLK2_50), .rst(1'b0), .d(req), .q(req_s));
    always_ff @(posedge MAX10_CLK1_50) begin
        n <= n + 16'd1;
        if (!req && !ack_s) begin               // the value changes only while no request is up and none is being answered
            hold <= n;
            req  <= 1'b1;
        end else if (ack_s) req <= 1'b0;
    end
    logic [15:0] got = '0, shown = '0;          // got[n] feeds only shown[n], so the analyser lists sixteen possible chains
    always_ff @(posedge MAX10_CLK2_50) begin
        ack <= req_s;
        if (req_s && !ack) got <= hold;
        shown <= got;
    end
    assign LEDR = shown[15:8] ^ shown[7:0];
endmodule
