// Simulation-only stand-in for BUFGCTRL. Vivado supplies the real primitive in synthesis.
`ifndef SYNTHESIS

// Glitch-free 2:1 clock mux (behavioural), as BUFGCTRL with CE tied 1 and IGNORE 0: each side is enabled
// on the falling edge of its own clock only when its select is asked for and the other side is off.
// The design instantiates it with no parameter overrides and S0 = 1 at configuration, so side 0 is
// the one preselected here (the real primitive reaches the same state as soon as S0 = 1 is seen).
module BUFGCTRL #(
    parameter int INIT_OUT = 0,
    parameter string PRESELECT_I0 = "TRUE",
    parameter string PRESELECT_I1 = "FALSE"
) (
    input  logic I0,
    input  logic I1,
    input  logic S0,
    input  logic S1,
    input  logic CE0,
    input  logic CE1,
    input  logic IGNORE0,
    input  logic IGNORE1,
    output logic O
);
    logic en0;
    logic en1;
    sim_bufgmux_side #(.INIT(PRESELECT_I0 == "TRUE")) u_s0 (.clk(I0), .want(S0 & CE0), .other_en(en1), .en(en0));
    sim_bufgmux_side #(.INIT(PRESELECT_I1 == "TRUE")) u_s1 (.clk(I1), .want(S1 & CE1), .other_en(en0), .en(en1));
    assign O = (I0 & en0) | (I1 & en1);
endmodule

`endif
