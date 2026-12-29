// f19_bound_refined_top.sv: brief 368 seeded fault. not a fault: a bus bound with a tighter bound on one of its bits.
module f19_bound_refined_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [3:0] LEDR
);
    logic [3:0] bin = '0, gray_q = '0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic [3:0] s1 = '0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic [3:0] s2 = '0;
    always_ff @(posedge MAX10_CLK1_50) begin
        bin    <= bin + 4'd1;
        gray_q <= bin ^ (bin >> 1);
    end
    always_ff @(posedge MAX10_CLK2_50) begin
        s1 <= gray_q;
        s2 <= s1;
    end
    assign LEDR = s2;
endmodule
