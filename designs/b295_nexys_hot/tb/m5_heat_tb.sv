// m5_heat_tb.sv: the heater control register's safeguards (brief 295): no reading, no heat; the keepalive; the over-temperature latch; the clear; the off command.
`timescale 1ns/1ps
module m5_heat_tb;
    logic clk = 1'b0, rst = 1'b1, wr = 1'b0;
    logic [31:0] wdata = '0, status;
    logic [15:0] temp_raw = 16'd0;
    logic [15:0] en;
    int errors = 0;
    m5_heat_ctl #(.NB(16), .KA_CLKS(200)) dut (.clk(clk), .rst(rst), .wr(wr), .wdata(wdata), .temp_raw(temp_raw), .en(en), .status(status));
    always #5 clk = ~clk;

    task automatic write(input logic [31:0] v);
        @(negedge clk); wr = 1'b1; wdata = v; @(negedge clk); wr = 1'b0;
    endtask
    task automatic expect_en(input string what, input logic [15:0] want);
        repeat (3) @(negedge clk);
        if (en !== want) begin errors++; $display("FAIL %s: en=%h want %h status=%h", what, en, want, status); end
        else $display("ok   %s: en=%h status=%h", what, en, status);
    endtask

    initial begin
        repeat (4) @(negedge clk); rst = 1'b0;
        write(32'h0000_00FF);
        expect_en("no temperature reading: off", 16'h0000);
        temp_raw = 16'h9000;                                   // about 29 C
        write(32'h0000_00FF);
        expect_en("reading present: banks run", 16'h00FF);
        repeat (260) @(negedge clk);
        if (en !== 16'h0 || status[17] !== 1'b1) begin errors++; $display("FAIL keepalive: en=%h status=%h", en, status); end
        else $display("ok   keepalive ran out: off, timeout latch set, status=%h", status);
        write(32'h0000_00FF);
        expect_en("write without clear after timeout: still off", 16'h0000);
        write(32'h8000_000F);
        expect_en("write with clear: banks run again", 16'h000F);
        temp_raw = 16'd45923;                                  // 80 C
        expect_en("80 C: off at once", 16'h0000);
        temp_raw = 16'h9000;
        write(32'h0000_00FF);
        expect_en("after 80 C, no clear: stays off (latch)", 16'h0000);
        if (status[16] !== 1'b1) begin errors++; $display("FAIL ot latch status=%h", status); end
        write(32'h8000_00FF);
        expect_en("clear with the die cool: runs", 16'h00FF);
        temp_raw = 16'd45923;
        write(32'h8000_00FF);
        expect_en("clear while still at 80 C: stays off", 16'h0000);
        temp_raw = 16'h9000;
        write(32'h8000_0003);
        expect_en("clear, cool: two banks", 16'h0003);
        write(32'h0000_0000);
        expect_en("off command", 16'h0000);
        write(32'h0000_0005);
        repeat (150) begin @(negedge clk); end
        write(32'h0000_0005);                                   // a rewrite inside the keepalive keeps it running
        repeat (150) begin @(negedge clk); end
        expect_en("rewritten inside the keepalive: still running", 16'h0005);
        rst = 1'b1; repeat (3) @(negedge clk); rst = 1'b0;
        expect_en("reset: off", 16'h0000);
        $display("DONE errors=%0d", errors);
        $finish;
    end
endmodule
