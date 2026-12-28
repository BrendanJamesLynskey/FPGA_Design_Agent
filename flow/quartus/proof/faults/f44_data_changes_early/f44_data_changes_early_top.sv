// f44_data_changes_early_top.sv: brief 460 seeded fault. the next value comes two sending clocks after the request, before the other side has taken the last one
module f44_data_changes_early_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [7:0] LEDR
);
    logic [9:0] n = '0;
    logic [7:0] hold = '0;
    logic req = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        n <= n + 1'b1;
        if (n == '1) req <= ~req;
        if (n == 10'd1) hold <= hold + 8'd37;        // too early: the other side needs up to three of its clocks
    end
    logic req_s, req_d = 1'b0;
    logic [7:0] got = '0;
    sync2 #(.WIDTH(1)) u_req (.clk(MAX10_CLK2_50), .rst(1'b0), .d(req), .q(req_s));
    always_ff @(posedge MAX10_CLK2_50) begin
        req_d <= req_s;
        if (req_s != req_d) got <= hold;
    end
    assign LEDR = got;
endmodule
