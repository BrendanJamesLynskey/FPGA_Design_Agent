// f21_crossings_done_right_top.sv: brief 458 harmless twin. a marked synchroniser, a dual-clock memory with Gray pointers, and data held behind a synchronised enable.
module f21_crossings_done_right_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [8:0] LEDR
);
    logic [7:0] wdata = '0, hold = '0;
    logic [4:0] wbin = '0, wgray = '0;
    logic [7:0] mem [16];
    logic req = 1'b0;
    logic [9:0] n = '0;
    always_ff @(posedge MAX10_CLK1_50) begin
        n <= n + 1'b1;
        if (n[1:0] == '1) begin
            wdata <= wdata + 8'd37;
            mem[wbin[3:0]] <= wdata;
            wbin  <= wbin + 1'b1;
            wgray <= (wbin + 1'b1) ^ ((wbin + 1'b1) >> 1);
        end
        if (n == '1) begin        // the held value changes only when the request toggles, long before the other side samples it
            hold <= wdata;
            req  <= ~req;
        end
    end
    logic req_s, req_d = 1'b0;
    logic [7:0] got = '0, rd = '0;
    logic [4:0] rbin = '0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic [4:0] g1 = '0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic [4:0] g2 = '0;
    sync2 #(.WIDTH(1)) u_req (.clk(MAX10_CLK2_50), .rst(1'b0), .d(req), .q(req_s));
    always_ff @(posedge MAX10_CLK2_50) begin
        g1 <= wgray;
        g2 <= g1;
        req_d <= req_s;
        if (req_s != req_d) got <= hold;
        rd <= mem[rbin[3:0]];
        if ((rbin ^ (rbin >> 1)) != g2) rbin <= rbin + 1'b1;
    end
    assign LEDR = {^got, rd};
endmodule
