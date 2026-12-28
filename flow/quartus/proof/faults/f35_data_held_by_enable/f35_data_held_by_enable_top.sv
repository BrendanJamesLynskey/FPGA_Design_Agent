// f35_data_held_by_enable_top.sv: brief 458 harmless twin. data held still behind a synchronised enable. post_synth_cdc_synchronised (D101) fails it all the same: a false alarm of that gate, kept here as a record.
module f35_data_held_by_enable_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [7:0] LEDR
);
    logic [9:0] n = '0;
    logic [7:0] hold = '0;
    logic req = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        n <= n + 1'b1;
        if (n == '1) begin        // the held value changes only when the request toggles, long before the other side samples it
            hold <= hold + 8'd37;
            req  <= ~req;
        end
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
