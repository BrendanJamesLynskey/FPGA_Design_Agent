// Bit-exact bench for every brief-311 mapping (Icarus, -g2012). Defines: DUT (module name), B, AW, PAR (1 = one patch per clock), LOADW (1 = load weights
// through the write port first), WA (write-address bits), DATA (directory with patch_b*.hex, acc_b*.hex, wload_b*.hex).
`timescale 1ns/1ps
module p7_tb;
    localparam W = 72 * `B;
    localparam NV = `NV;
    logic clk = 0;
    always #1 clk = ~clk;
    logic in_valid = 0;
    logic [W-1:0] in_patch = '0;
    logic w_we = 0;
    logic [`WA-1:0] w_addr = '0;
    logic [`WDW-1:0] w_data = '0;
    wire out_valid;
    wire [8*`AW-1:0] out_acc;
    logic [W-1:0] patch [0:NV-1];
    logic [8*`AW-1:0] expv [0:NV-1];
    logic [`B-1:0] wl [0:575];
    logic [W-1:0] ww [0:7];
`ifdef LOADW
    `DUT dut (.clk(clk), .in_valid(in_valid), .in_patch(in_patch), .w_we(w_we), .w_addr(w_addr), .w_data(w_data), .out_valid(out_valid), .out_acc(out_acc));
`elsif URAMW
    `DUT dut (.clk(clk), .in_valid(in_valid), .in_patch(in_patch), .w_we(w_we), .w_addr(w_addr), .w_data(w_data), .out_valid(out_valid), .out_acc(out_acc));
`elsif RAMW
    `DUT dut (.clk(clk), .in_valid(in_valid), .in_patch(in_patch), .w_we(w_we), .w_addr(w_addr), .w_data(w_data), .out_valid(out_valid), .out_acc(out_acc));
`else
    `DUT dut (.clk(clk), .in_valid(in_valid), .in_patch(in_patch), .out_valid(out_valid), .out_acc(out_acc));
`endif
    integer i, errs, got, first_lat, last_lat, cyc;
    integer sent_cycle [0:NV-1];
    initial begin
        $readmemh({`DATA, "/patch_b", `BS, ".hex"}, patch);
        $readmemh({`DATA, "/acc_b", `BS, ".hex"}, expv);
        errs = 0; got = 0; first_lat = -1; last_lat = -1; cyc = 0;
`ifdef URAMW
        $readmemh({`DATA, "/wword_b", `BS, ".hex"}, ww);
        repeat (3) @(posedge clk);
        for (i = 0; i < 8; i++) begin
            w_we <= 1; w_addr <= i; w_data <= ww[i];
            @(posedge clk);
        end
        w_we <= 0;
        repeat (3) @(posedge clk);
`endif
`ifdef LOADW
        $readmemh({`DATA, "/wload_b", `BS, ".hex"}, wl);
        repeat (3) @(posedge clk);
        for (i = 0; i < 576; i++) begin
            w_we <= 1; w_addr <= i; w_data <= wl[i];
            @(posedge clk);
        end
        w_we <= 0;
        repeat (3) @(posedge clk);
`endif
        repeat (3) @(posedge clk);
        for (i = 0; i < NV; i++) begin
            in_valid <= 1; in_patch <= patch[i]; sent_cycle[i] = cyc;
            @(posedge clk);
            in_valid <= 0; in_patch <= '0;
            repeat (`GAP) @(posedge clk);
        end
        repeat (40) @(posedge clk);
        if (got != NV) begin errs = errs + 1; $display("count mismatch: got %0d of %0d", got, NV); end
        $display("RESULT %s vectors=%0d errors=%0d latency_first=%0d latency_last=%0d", `DUTS, NV, errs, first_lat, last_lat);
        $finish;
    end
    always @(posedge clk) cyc <= cyc + 1;
    // out_valid at edge e (sampled) belongs to the patch whose in_valid was sampled latency edges earlier; the n-th valid is vector n
    always @(posedge clk) if (out_valid) begin
        if (got < NV) begin
            if (out_acc !== expv[got]) begin errs = errs + 1; if (errs < 4) $display("mismatch at vector %0d: got %h exp %h", got, out_acc, expv[got]); end
            // in_valid was driven (nonblocking) after the edge numbered sent_cycle+1 ... latency counted from the edge that samples in_valid
            if (first_lat < 0) first_lat = cyc - sent_cycle[got] - 1;
            last_lat = cyc - sent_cycle[got] - 1;
        end
        got = got + 1;
    end
endmodule
