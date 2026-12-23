// f12_amd_attributes_top.sv: brief 368 seeded fault. AMD attributes (DONT_TOUCH, fsm_safe_state) that Quartus does not recognise.
module f12_amd_attributes_top (
    input  logic       MAX10_CLK1_50,
    output logic [3:0] LEDR
);
    (* DONT_TOUCH = "TRUE" *) logic [3:0] held = '0;
    (* fsm_safe_state = "reset_state" *) logic [1:0] st = 2'd0;
    logic [22:0] c = '0;
    always_ff @(posedge MAX10_CLK1_50) begin
        c <= c + 1'b1;
        if (c == '1) st <= (st == 2'd2) ? 2'd0 : st + 1'b1;
        held <= {st, st};
    end
    assign LEDR = held;
endmodule
