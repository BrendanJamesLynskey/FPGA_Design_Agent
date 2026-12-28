// f41_data_changes_under_enable_top.sv: brief 460 seeded fault. the enable is synchronised as in f35, but the data changes on every clock of the sender. The netlist's paths are those of f35; the simulation of its bench tells them apart.
module f41_data_changes_under_enable_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [7:0] LEDR
);
    logic [9:0] n = '0;
    logic [7:0] hold = '0;
    logic req = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        n <= n + 1'b1;
        hold <= hold + 8'd37;     // not held: it changes while the other clock samples it
        if (n == '1) req <= ~req;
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
