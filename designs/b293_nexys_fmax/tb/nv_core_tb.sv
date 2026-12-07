// nv_core_tb.sv: simulates nv_core as it is (test clock driven directly) and prints the signature of one start of the test.
// Parameters (-P on the command line): BLOCK, IMPL_SEL, MAX_PAYLOAD, NCYC. Output: one line "NV-SIM sig=... nfold=... cycles=...".
`timescale 1ns/1ps
module nv_core_tb;
    parameter int BLOCK = 0, IMPL_SEL = 0, MAX_PAYLOAD = 1472, NCYC = 1 << 21;
    logic clk = 0, rst = 1, go = 0, gate = 0, fclr = 0, done;
    logic [31:0] sig;
    logic [23:0] nfold, fcnt;
    always #2.5 clk = ~clk;
    nv_core #(.BLOCK(BLOCK), .IMPL_SEL(IMPL_SEL), .MAX_PAYLOAD(MAX_PAYLOAD), .NCYC(NCYC)) dut (
        .clk(clk), .rst(rst), .go(go), .done(done), .sig(sig), .nfold(nfold), .gate(gate), .fclr(fclr), .fcnt(fcnt));
    integer cycles = 0;
    initial begin
        repeat (8) @(posedge clk);
        rst <= 0;
        repeat (4) @(posedge clk);
        go <= 1;
        while (!done) begin @(posedge clk); cycles++; end
        $display("NV-SIM sig=%08x nfold=%0d cycles=%0d", sig, nfold, cycles);
        // a second start must give the same signature
        go <= 0; repeat (4) @(posedge clk);
        go <= 1; cycles = 0;
        repeat (4) @(posedge clk);
        while (!done) begin @(posedge clk); cycles++; end
        $display("NV-SIM sig=%08x nfold=%0d cycles=%0d (second start)", sig, nfold, cycles);
        $finish;
    end
endmodule
