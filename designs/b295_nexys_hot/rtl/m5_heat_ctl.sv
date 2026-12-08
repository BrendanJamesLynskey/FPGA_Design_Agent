// m5_heat_ctl.sv: the heater's control register and its three hardware safeguards (brief 295), on the 100 MHz board clock.
//
// The host writes a bank mask; the banks it names run only while all of these hold:
//   - the XADC has delivered a die temperature (raw code at or above VALID_CODE, about -21 C), so a dead sensor never leaves the heater on;
//   - the die temperature has never reached OT_CODE (80 C) since the latches were last cleared (the over-temperature latch);
//   - the host wrote this register within the last KA_CLKS clocks (the keepalive: a host that stops, crashes or loses the UART switches the heater
//     off by itself, and the timeout latch records it).
// A write sets the mask (bits NB-1:0) and reloads the keepalive; a write with bit 31 set first clears the two latches. A write of 0 is the "off" command and
// is always accepted. Reset clears the mask and both latches.

module m5_heat_ctl #(
    parameter int          NB         = 16,
    parameter int          KA_CLKS    = 500_000_000,   // 5 s at 100 MHz
    parameter logic [15:0] OT_CODE    = 16'd45923,     // 80 C: ceil((80 + 273.15) / 503.975 * 65536)
    parameter logic [15:0] VALID_CODE = 16'h8000       // about -21 C and above
) (
    input  logic          clk,
    input  logic          rst,
    input  logic          wr,            // a write to the heater register this clock
    input  logic [31:0]   wdata,
    input  logic [15:0]   temp_raw,      // XADC temperature code (m4_xadc)
    output logic [NB-1:0] en,            // the banks that are running (registered)
    output logic [31:0]   status
);
    logic [NB-1:0] want;
    logic          ot, tmo;
    logic [31:0]   ka;
    logic          valid;

    assign valid  = temp_raw >= VALID_CODE;
    assign status = {8'(NB), 5'd0, valid, tmo, ot, en};

    always_ff @(posedge clk) begin
        if (rst) begin
            want <= '0; ot <= 1'b0; tmo <= 1'b0; ka <= '0; en <= '0;
        end else begin
            if (temp_raw >= OT_CODE) ot <= 1'b1;
            if (wr) begin
                ka <= 32'(KA_CLKS);
                if (wdata[31]) begin ot <= (temp_raw >= OT_CODE); tmo <= 1'b0; end
                want <= wdata[NB-1:0];
            end else if (ka != 32'd0) begin
                ka <= ka - 32'd1;
            end else if (want != '0) begin
                tmo <= 1'b1; want <= '0;
            end
            en <= (ot || tmo || !valid || (temp_raw >= OT_CODE)) ? '0 : want;
        end
    end
endmodule
