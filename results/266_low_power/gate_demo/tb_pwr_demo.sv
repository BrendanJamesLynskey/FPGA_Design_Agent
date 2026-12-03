// Bench for pwr_demo: SCENARIO=active  -> `en` high for 256 clocks, then low for 4,744 (one burst every 5,000 clocks), three bursts
//                     SCENARIO=idle    -> `en` low throughout (15,000 clocks)
// Input data changes only while en is high. 50 MHz clock. Under -d NETLIST the DUT is the routed funcsim netlist.
`timescale 1ns/1ps
module tb_pwr_demo;
    reg clk = 1'b0;
    reg en = 1'b0;
    reg [31:0] d = 32'h1;
    wire [31:0] q;
    always #10 clk = ~clk;
`ifdef NETLIST
    pwr_demo dut (
`include "net_conn.svh"
    );
`else
    pwr_demo #(.MODE(`MODE)) dut (.clk(clk), .en(en), .d(d), .q(q));
`endif
    reg [255:0] scenario;
    integer b, c;
    initial begin
        if (!$value$plusargs("SCENARIO=%s", scenario)) scenario = "active";
        repeat (50) @(negedge clk);
        for (b = 0; b < 3; b = b + 1) begin
            if (scenario == "active") begin
                en = 1'b1;
                for (c = 0; c < 256; c = c + 1) begin d = {d[30:0], d[31] ^ d[21] ^ d[1] ^ d[0]}; @(negedge clk); end
                en = 1'b0;
                repeat (4744) @(negedge clk);
            end else repeat (5000) @(negedge clk);
        end
        $finish;
    end
endmodule
