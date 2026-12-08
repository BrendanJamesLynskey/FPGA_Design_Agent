// m6_core_tb.sv: simulates m6_core as it is (test clock driven directly, the pad modelled as a wire) and prints the result of two starts of the test.
// Parameters (-P on the command line): IMPL_SEL (0 fabric registers, 1 IOB), NCYC, FAULT, PADMODE (0 wire, 1 the pad value one clock late = a loop longer than the period,
// 2 the pad stuck high).
// Output: one line "M6-SIM sig=... nfold=... cycles=... errcnt=... sub=...", twice (a second start must give the same).
`timescale 1ns/1ps
module m6_core_tb;
    parameter int IMPL_SEL = 0, NCYC = 1 << 12, FAULT = 0, PADMODE = 0;
    logic clk = 0, rst = 1, go = 0, gate = 0, fclr = 0, done;
    logic [31:0] sig;
    logic [23:0] nfold, fcnt, errcnt;
    logic [127:0] errmask;
    logic pad_o, pad_i, pad_late;
    always #2.5 clk = ~clk;
    always_ff @(posedge clk) pad_late <= pad_o;
    assign pad_i = PADMODE == 0 ? pad_o : PADMODE == 1 ? pad_late : 1'b1;
    m6_core #(.BLOCK(5), .IMPL_SEL(IMPL_SEL), .NCYC(NCYC), .FAULT(FAULT)) dut (
        .clk(clk), .rst(rst), .go(go), .done(done), .sig(sig), .nfold(nfold), .gate(gate), .fclr(fclr), .fcnt(fcnt),
        .errcnt(errcnt), .errmask(errmask), .pad_o(pad_o), .pad_i(pad_i));
    integer cycles = 0;
    initial begin
        repeat (8) @(posedge clk);
        rst <= 0;
        repeat (4) @(posedge clk);
        go <= 1;
        while (!done) begin @(posedge clk); cycles++; end
        $display("M6-SIM sig=%08x nfold=%0d cycles=%0d errcnt=%0d sub=%08x %08x %08x", sig, nfold, cycles, errcnt, errmask[127:96], errmask[95:64], errmask[63:32]);
        go <= 0; repeat (4) @(posedge clk);
        go <= 1; cycles = 0;
        repeat (4) @(posedge clk);
        while (!done) begin @(posedge clk); cycles++; end
        $display("M6-SIM sig=%08x nfold=%0d cycles=%0d errcnt=%0d sub=%08x %08x %08x (second start)", sig, nfold, cycles, errcnt, errmask[127:96], errmask[95:64], errmask[63:32]);
        $finish;
    end
endmodule
