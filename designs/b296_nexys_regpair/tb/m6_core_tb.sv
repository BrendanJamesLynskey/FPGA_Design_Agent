// m6_core_tb.sv: simulates m6_core as it is (test clock driven directly) and prints the signature of one start of the test.
// Parameters (-P on the command line): BLOCK (3 arp_responder, 4 igmp_join), IMPL_SEL (0 base, 1 reg_in), NCYC.
// Output: one line "M6-SIM sig=... nfold=... cycles=... errcnt=... errmask=...", twice (a second start must give the same).
`timescale 1ns/1ps
module m6_core_tb;
    parameter int BLOCK = 3, IMPL_SEL = 0, NCYC = 1 << 12, FAULT = 0;
    logic clk = 0, rst = 1, go = 0, gate = 0, fclr = 0, done;
    logic [31:0] sig;
    logic [23:0] nfold, fcnt, errcnt;
    logic [127:0] errmask;
    always #2.5 clk = ~clk;
    m6_core #(.BLOCK(BLOCK), .IMPL_SEL(IMPL_SEL), .NCYC(NCYC), .FAULT(FAULT)) dut (
        .clk(clk), .rst(rst), .go(go), .done(done), .sig(sig), .nfold(nfold), .gate(gate), .fclr(fclr), .fcnt(fcnt),
        .errcnt(errcnt), .errmask(errmask));
    integer cycles = 0, tx_frames = 0, events = 0, lk_hits = 0;
    // stimulus counters (first start); FAULT 1 inverts bit 3 of the transmit byte the wrapper observes on every 97th clock (a test hook in the wrapper),
    // so that only the transmit group of the signature should notice
    generate if (BLOCK == 3) begin : g_cnt
        always @(posedge clk) begin
            if (dut.g_arp.u_w.m_v && dut.g_arp.u_w.m_last) tx_frames++;
            if (dut.g_arp.u_w.e_rq | dut.g_arp.u_w.e_rp | dut.g_arp.u_w.e_tp | dut.g_arp.u_w.e_tq | dut.g_arp.u_w.e_ln) events++;
            if (dut.g_arp.u_w.lk_done && dut.g_arp.u_w.lk_hit) lk_hits++;
        end
    end else begin : g_cnt
        always @(posedge clk) begin
            if (dut.g_igmp.u_w.m_v && dut.g_igmp.u_w.m_last) tx_frames++;
            if (dut.g_igmp.u_w.e_q | dut.g_igmp.u_w.e_r | dut.g_igmp.u_w.e_l | dut.g_igmp.u_w.e_s) events++;
        end
    end endgenerate
    initial begin
        repeat (8) @(posedge clk);
        rst <= 0;
        repeat (4) @(posedge clk);
        go <= 1;
        while (!done) begin @(posedge clk); cycles++; end
        $display("M6-SIM sig=%08x nfold=%0d cycles=%0d errcnt=%0d sub=%08x %08x %08x", sig, nfold, cycles, errcnt, errmask[127:96], errmask[95:64], errmask[63:32]);
        $display("M6-STIM tx_frames=%0d events=%0d lk_hits=%0d", tx_frames, events, lk_hits);
        go <= 0; repeat (4) @(posedge clk);
        go <= 1; cycles = 0;
        repeat (4) @(posedge clk);
        while (!done) begin @(posedge clk); cycles++; end
        $display("M6-SIM sig=%08x nfold=%0d cycles=%0d errcnt=%0d sub=%08x %08x %08x (second start)", sig, nfold, cycles, errcnt, errmask[127:96], errmask[95:64], errmask[63:32]);
        $finish;
    end
endmodule
