// f43_wide_value_held_top.sv: brief 460 harmless twin. a value of 40 bits held behind a synchronised enable: more registers than Design Assistant names unless it is told to.
module f43_wide_value_held_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [0:0] LEDR
);
    logic [9:0] n = '0;
    logic [39:0] hold = '0;
    logic req = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        n <= n + 1'b1;
        if (n == '1) begin        // the held value changes only when the request toggles
            hold <= hold + 40'd1099511627;
            req  <= ~req;
        end
    end
    logic req_s, req_d = 1'b0;
    logic [39:0] got = '0;
    sync2 #(.WIDTH(1)) u_req (.clk(MAX10_CLK2_50), .rst(1'b0), .d(req), .q(req_s));
    always_ff @(posedge MAX10_CLK2_50) begin
        req_d <= req_s;
        if (req_s != req_d) got <= hold;
    end
    assign LEDR = ^got;
endmodule
