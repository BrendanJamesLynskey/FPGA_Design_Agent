// f40_enable_not_synchronised_top.sv: brief 460 seeded fault. data loaded on an enable that is not synchronised, in a design that has a right synchroniser for another signal.
module f40_enable_not_synchronised_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [8:0] LEDR
);
    logic [9:0] n = '0;
    logic [7:0] hold = '0;
    logic req = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        n <= n + 1'b1;
        if (n == '1) begin        // the held value changes only when the request toggles
            hold <= hold + 8'd37;
            req  <= ~req;
        end
    end
    logic beat = 1'b0, beat_s;
    always_ff @(posedge MAX10_CLK1_50) if (n[3:0] == '1) beat <= ~beat;
    sync2 #(.WIDTH(1)) u_beat (.clk(MAX10_CLK2_50), .rst(1'b0), .d(beat), .q(beat_s));
    logic req_d = 1'b0;
    logic [7:0] got = '0;
    always_ff @(posedge MAX10_CLK2_50) begin
        req_d <= req;                      // one register, and req itself is used beside it
        if (req != req_d) got <= hold;
    end
    assign LEDR = {beat_s, got};
endmodule
