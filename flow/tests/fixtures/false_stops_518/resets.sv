// Brief 518: reset synchronisers written in place, right and with one fault each. Read by Yosys in test_518_false_stops.py and by Vivado (vivado_518.tcl).
module resets (
    input  logic clk, clk2, arst, other, d,
    output logic [9:0] q
);
    // right: three marked stages, a constant into the first
    (* ASYNC_REG = "TRUE" *) logic [2:0] ok = '1;
    always_ff @(posedge clk or posedge arst) if (arst) ok <= '1; else ok <= {ok[1:0], 1'b0};
    // right: active low, two stages written one by one
    (* ASYNC_REG = "TRUE" *) logic lo_a, lo_b;
    always_ff @(posedge clk or posedge arst) if (arst) begin lo_a <= 1'b0; lo_b <= 1'b0; end else begin lo_a <= 1'b1; lo_b <= lo_a; end
    // f_one: one stage only
    (* ASYNC_REG = "TRUE" *) logic f_one = 1'b1;
    always_ff @(posedge clk or posedge arst) if (arst) f_one <= 1'b1; else f_one <= 1'b0;
    // f_bare: no mark
    logic [2:0] f_bare = '1;
    always_ff @(posedge clk or posedge arst) if (arst) f_bare <= '1; else f_bare <= {f_bare[1:0], 1'b0};
    // f_data: the first stage takes data, not a constant
    (* ASYNC_REG = "TRUE" *) logic [1:0] f_data = '1;
    always_ff @(posedge clk or posedge arst) if (arst) f_data <= '1; else f_data <= {f_data[0], d};
    // f_same: the constant is what the reset sets, so the release never comes
    (* ASYNC_REG = "TRUE" *) logic [1:0] f_same = '1;
    always_ff @(posedge clk or posedge arst) if (arst) f_same <= '1; else f_same <= {f_same[0], 1'b1};
    // f_clk: the second stage is on another clock
    (* ASYNC_REG = "TRUE" *) logic f_clk_a = 1'b1, f_clk_b = 1'b1;
    always_ff @(posedge clk  or posedge arst) if (arst) f_clk_a <= 1'b1; else f_clk_a <= 1'b0;
    always_ff @(posedge clk2 or posedge arst) if (arst) f_clk_b <= 1'b1; else f_clk_b <= f_clk_a;
    // f_ctl: the second stage has another reset
    (* ASYNC_REG = "TRUE" *) logic f_ctl_a = 1'b1, f_ctl_b = 1'b1;
    always_ff @(posedge clk or posedge arst)  if (arst)  f_ctl_a <= 1'b1; else f_ctl_a <= 1'b0;
    always_ff @(posedge clk or posedge other) if (other) f_ctl_b <= 1'b1; else f_ctl_b <= f_ctl_a;
    // f_tap: the first stage, which can be metastable, is used
    (* ASYNC_REG = "TRUE" *) logic [1:0] f_tap = '1;
    always_ff @(posedge clk or posedge arst) if (arst) f_tap <= '1; else f_tap <= {f_tap[0], 1'b0};
    logic tapped; always_ff @(posedge clk) tapped <= f_tap[0] & d;
    // f_raw: a register beside a right synchroniser that takes the raw reset
    logic f_raw; always_ff @(posedge clk or posedge arst) if (arst) f_raw <= 1'b0; else f_raw <= d;
    // used the right way
    logic use_ok; always_ff @(posedge clk) if (ok[2]) use_ok <= 1'b0; else use_ok <= d;
    logic use_lo; always_ff @(posedge clk) if (!lo_b) use_lo <= 1'b0; else use_lo <= d;
    assign q = {f_raw, tapped, f_tap[1], f_ctl_b, f_clk_b, f_same[1], f_data[1], f_bare[2] ^ f_one, use_lo, use_ok};
endmodule
