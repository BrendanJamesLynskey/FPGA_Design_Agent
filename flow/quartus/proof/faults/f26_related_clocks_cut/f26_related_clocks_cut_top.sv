// f26_related_clocks_cut_top.sv: brief 458 seeded fault. a PLL clock and its reference declared asynchronous, which hides an unsynchronised timed path.
module f26_related_clocks_cut_top (
    input  logic       MAX10_CLK1_50,
    output logic [0:0] LEDR
);
    logic [4:0] pc;
    logic fast;
    altpll #(.intended_device_family("MAX 10"), .lpm_type("altpll"), .operation_mode("NORMAL"), .pll_type("AUTO"), .inclk0_input_frequency(20000),
             .compensate_clock("CLK0"), .clk0_multiply_by(2), .clk0_divide_by(1), .clk0_duty_cycle(50), .clk0_phase_shift("0"), .width_clock(5),
             .port_inclk0("PORT_USED"), .port_clk0("PORT_USED"), .port_areset("PORT_UNUSED"), .port_locked("PORT_UNUSED"))
        u_pll (.inclk({1'b0, MAX10_CLK1_50}), .clk(pc));
    assign fast = pc[0];
    logic [22:0] c = '0;
    logic [3:0]  r = '0;
    always_ff @(posedge MAX10_CLK1_50) c <= c + 1'b1;
    always_ff @(posedge fast) r <= c[22:19] ^ r;       // one source for both clocks, so the crossing is an ordinary timed path
    assign LEDR = r[0:0];
endmodule
