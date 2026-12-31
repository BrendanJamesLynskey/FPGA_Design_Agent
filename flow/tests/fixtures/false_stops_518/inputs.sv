// Brief 518: inputs with set_max_delay -datapath_only and nothing else (vivado_518.tcl), right and with one fault each.
module inputs (
    input  logic clk, ok, f_plain, f_tap, f_two, f_half,
    output logic [4:0] q
);
    (* ASYNC_REG = "TRUE" *) logic [1:0] s_ok, s_tap, s_two;
    logic plain, tap, two;
    always_ff @(posedge clk) begin
        s_ok  <= {s_ok[0], ok};
        plain <= f_plain;                                  // no synchroniser
        s_tap <= {s_tap[0], f_tap};   tap <= s_tap[0];     // the first stage is read by logic
        s_two <= {s_two[0], f_two};   two <= f_two;        // a second register takes the pin beside the synchroniser
    end
    logic half; always_ff @(posedge clk) half <= f_half;   // set_input_delay -max only: the fault check_timing means
    assign q = {half, two ^ s_two[1], tap ^ s_tap[1], plain, s_ok[1]};
endmodule
