// pulse_count_chk.sv: assertion template for a pulse crossing (brief 252). Simulation only; not synthesisable.
//
// Counts the pulses in the source domain (a rising edge of src_pulse seen on src_clk) and in the destination domain (dest_pulse high on dest_clk) and checks:
//   no_invention  the destination never has counted more pulses than the source sent;
//   no_loss       when the source has been quiet for QUIET_DST_CYCLES destination clock edges (every pulse sent has had time to arrive), the counts are equal.
// A pulse lost to two source pulses too close together (flow/pulse_spacing.py gives the minimum) fails no_loss. Use: instantiate next to the crossing in the bench or
// bind it; set QUIET_DST_CYCLES above the crossing's latency in destination clocks (DEST_SYNC_FF + 3 covers xpm_cdc_pulse). Under flow/cdc_inject.py's delay model the latency is one
// cycle longer than nominal, so allow for it.
// The counts are exchanged without synchronisation on purpose: this module is a checker for a simulation, not a design. cocotb twin: flow/cdc_pulse_monitor.py (Icarus,
// the simulator the cocotb benches here run on, has no concurrent assertions; this file is written for xsim and Verilator --assert; it parses under xvlog 2025.2 (analysis only, brief 252) and has not been elaborated or simulated on any simulator).
module pulse_count_chk #(parameter int QUIET_DST_CYCLES = 8) (
    input wire src_clk, input wire src_pulse, input wire dest_clk, input wire dest_pulse
);
    int unsigned sent = 0, seen = 0, sent_q = 0, quiet = 0;
    bit sp_q = 1'b0;
    always @(posedge src_clk) begin
        sp_q <= src_pulse;
        if (src_pulse && !sp_q) sent <= sent + 1;
    end
    always @(posedge dest_clk) begin
        if (dest_pulse) seen <= seen + 1;
        sent_q <= sent;
        quiet  <= (sent != sent_q) ? 0 : (quiet == 32'hFFFF_FFFF ? quiet : quiet + 1);     // destination clocks since the source last sent a pulse
    end
    no_invention: assert property (@(posedge dest_clk) seen <= sent)
        else $error("pulse_count_chk: %0d destination pulses, only %0d source pulses", seen, sent);
    no_loss: assert property (@(posedge dest_clk) quiet >= QUIET_DST_CYCLES |-> seen == sent)
        else $error("pulse_count_chk: %0d source pulses, %0d destination pulses after the source went quiet (a pulse was lost)", sent, seen);
endmodule
