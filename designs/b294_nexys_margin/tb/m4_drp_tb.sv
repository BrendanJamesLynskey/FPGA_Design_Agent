// m4_drp_tb.sv: m4_drp_seq against a model of the MMCM's DRP (a memory of 128 registers, all ones at the start so that the kept bits show;
// DRDY three clocks after DEN) and of LOCKED (low while RST is high, high 40 clocks after it falls). Requests come from the plusargs
// +d=D +m=M +o=O; prints the registers the sequence wrote as "DRP 0x08=xxxx ..." and the request's status.
`timescale 1ns/1ps
module m4_drp_tb;
    logic clk = 0, rst = 1, start = 0;
    logic [7:0] req_d, req_m, req_o;
    logic busy, bad, mmcm_rst, den, dwe, drdy = 0, locked_raw = 0, locked_s0 = 0, locked_s = 0;
    logic [6:0] daddr;
    logic [15:0] di, dout = 0, mem [128];
    logic [7:0] cur_d, cur_m, cur_o;
    logic [15:0] n_done;
    always #5 clk = ~clk;
    m4_drp_seq #(.BUILD_D(8'd1), .BUILD_M(8'd10), .BUILD_O(8'd4)) dut (
        .clk(clk), .rst(rst), .start(start), .req_d(req_d), .req_m(req_m), .req_o(req_o), .busy(busy), .bad(bad), .mmcm_rst(mmcm_rst),
        .daddr(daddr), .den(den), .dwe(dwe), .di(di), .dout(dout), .drdy(drdy), .locked(locked_s), .cur_d(cur_d), .cur_m(cur_m), .cur_o(cur_o), .n_done(n_done));
    // DRP model
    integer cnt = 0; logic pend = 0, pwe = 0; logic [6:0] pa; logic [15:0] pd;
    always @(posedge clk) begin
        drdy <= 1'b0;
        if (den) begin pend <= 1; cnt <= 0; pwe <= dwe; pa <= daddr; pd <= di; end
        else if (pend) begin
            cnt <= cnt + 1;
            if (cnt == 2) begin
                pend <= 0; drdy <= 1; dout <= mem[pa];
                if (pwe) mem[pa] <= pd;
            end
        end
    end
    // LOCKED model
    integer lc = 0;
    always @(posedge clk) begin
        if (mmcm_rst) begin locked_raw <= 0; lc <= 0; end
        else if (lc < 40) lc <= lc + 1;
        else locked_raw <= 1;
        locked_s0 <= locked_raw; locked_s <= locked_s0;
    end
    // a write while RST is low would be a protocol error
    always @(posedge clk) if ((den || dwe) && !mmcm_rst) $display("ERROR: DRP access with RST low");
    integer i, d, m, o; string s;
    initial begin
        for (i = 0; i < 128; i++) mem[i] = 16'hFFFF;
        repeat (4) @(posedge clk);
        rst <= 0;
        repeat (4) @(posedge clk);
        if ($value$plusargs("d=%d", d) && $value$plusargs("m=%d", m) && $value$plusargs("o=%d", o)) begin
            req_d = d; req_m = m; req_o = o;
            @(posedge clk); start <= 1; @(posedge clk); start <= 0;
            repeat (6) @(posedge clk);
            i = 0;
            while (busy && i < 100000) begin @(posedge clk); i++; end
            $display("DRP cur=%0d,%0d,%0d n_done=%0d bad=%0d busy=%0d cycles=%0d", cur_d, cur_m, cur_o, n_done, bad, busy, i);
            $display("DRP 08=%04x 09=%04x 14=%04x 15=%04x 16=%04x 18=%04x 19=%04x 1a=%04x 28=%04x 4e=%04x 4f=%04x",
                     mem[8'h08], mem[8'h09], mem[8'h14], mem[8'h15], mem[8'h16], mem[8'h18], mem[8'h19], mem[8'h1a], mem[8'h28], mem[8'h4e], mem[8'h4f]);
            $finish;
        end
        $display("DRP no request"); $finish;
    end
endmodule
