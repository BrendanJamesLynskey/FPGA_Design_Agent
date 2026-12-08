// m5_heater_tb.sv: the heater's banks (brief 295): a bank with its clock enabled changes every flip-flop on every clock edge; a bank with its clock disabled holds.
// The BUFGCE here is a behavioural model (the real one is a Vivado primitive).
`timescale 1ns/1ps
module BUFGCE (input I, input CE, output O);
    logic ce_l;
    always_latch if (!I) ce_l = CE;
    assign O = I & ce_l;
endmodule

module m5_heater_tb;
    logic clk = 1'b0;
    logic [1:0] en = 2'b00;
    int errors = 0, toggles = 0;
    m5_heater #(.NB(2), .W(8)) dut (.clk_h(clk), .en_h(en));
    always #5 clk = ~clk;
    logic [7:0] prev;
    initial begin
        repeat (3) @(negedge clk);
        en = 2'b01;
        @(negedge clk); prev = dut.g_bank[0].q;
        repeat (10) begin
            @(negedge clk);
            if (dut.g_bank[0].q === ~prev) toggles++;
            prev = dut.g_bank[0].q;
        end
        if (toggles !== 10) begin errors++; $display("FAIL bank 0 toggled %0d of 10 clocks, q=%b", toggles, dut.g_bank[0].q); end
        else $display("ok   bank 0: every flip-flop changed on each of 10 clocks, q=%b", dut.g_bank[0].q);
        if (dut.g_bank[1].q !== 8'h00) begin errors++; $display("FAIL bank 1 moved while off: %b", dut.g_bank[1].q); end
        else $display("ok   bank 1 held at 0 while off");
        en = 2'b00;
        repeat (2) @(negedge clk);
        prev = dut.g_bank[0].q;
        repeat (5) @(negedge clk);
        if (dut.g_bank[0].q !== prev) begin errors++; $display("FAIL bank 0 moved after being switched off"); end
        else $display("ok   bank 0 holds after being switched off");
        $display("DONE errors=%0d", errors);
        $finish;
    end
endmodule
