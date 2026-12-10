// m4_core_tb.sv: simulates m4_core as it is (test clock driven directly) and prints the signature of one start of the test.
// Parameters (-P on the command line): BLOCK, IMPL_SEL, NCYC, and FAULT (0: none; the others flip a bit of the fast sum on chosen cycles,
// through a force on the fast sum register, to check that the on-chip comparison and the signature both notice a wrong sum).
// Output: one line "M4-SIM sig=... nfold=... cycles=... errcnt=... errmask=...", twice (a second start must give the same).
`timescale 1ns/1ps
module m4_core_tb;
    parameter int BLOCK = 2, IMPL_SEL = 0, NCYC = 1 << 12, FAULT = 0;
    logic clk = 0, rst = 1, go = 0, gate = 0, fclr = 0, done;
    logic [31:0] sig;
    logic [23:0] nfold, fcnt, errcnt;
    logic [127:0] errmask;
    always #2.5 clk = ~clk;
    m4_core #(.BLOCK(BLOCK), .IMPL_SEL(IMPL_SEL), .NCYC(NCYC)) dut (
        .clk(clk), .rst(rst), .go(go), .done(done), .sig(sig), .nfold(nfold), .gate(gate), .fclr(fclr), .fcnt(fcnt),
        .errcnt(errcnt), .errmask(errmask));
    integer cycles = 0, n = 0;
    // fault injection (BLOCK 2 only): flip bit 100 of the fast sum register on every 97th cycle, for the second start's check of the comparison
    generate if (BLOCK == 2) begin : g_fault
        always @(posedge clk) if (FAULT != 0 && dut.g_add.u_w.v[1]) begin
            n <= n + 1;
            if (n % 97 == 0) dut.g_add.u_w.sum_f <= dut.g_add.u_w.a_f + dut.g_add.u_w.b_f ^ (128'd1 << 100);
        end
    end endgenerate
    initial begin
        repeat (8) @(posedge clk);
        rst <= 0;
        repeat (4) @(posedge clk);
        go <= 1;
        while (!done) begin @(posedge clk); cycles++; end
        $display("M4-SIM sig=%08x nfold=%0d cycles=%0d errcnt=%0d errmask=%032x", sig, nfold, cycles, errcnt, errmask);
        go <= 0; repeat (4) @(posedge clk);
        go <= 1; cycles = 0; n = 0;
        repeat (4) @(posedge clk);
        while (!done) begin @(posedge clk); cycles++; end
        $display("M4-SIM sig=%08x nfold=%0d cycles=%0d errcnt=%0d errmask=%032x (second start)", sig, nfold, cycles, errcnt, errmask);
        $finish;
    end
endmodule
