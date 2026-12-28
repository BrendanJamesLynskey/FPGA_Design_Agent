// f38_first_stage_drives_a_pin_top.sv: brief 458 seeded fault. the first stage of a synchroniser, which may not have settled, also drives an output pin.
module f38_first_stage_drives_a_pin_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [1:0] LEDR
);
    logic [22:0] c = '0;
    logic t_q = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        c <= c + 1'b1;
        if (c[3:0] == '1) t_q <= ~t_q;
    end
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic s1 = 1'b0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic s2 = 1'b0;
    always_ff @(posedge MAX10_CLK2_50) begin
        s1 <= t_q;
        s2 <= s1;
    end
    assign LEDR = {s1, s2};
endmodule
