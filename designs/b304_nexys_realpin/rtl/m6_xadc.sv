// m6_xadc.sv: the XADC in its default mode, read through its DRP by a small poller on the board clock, so that the die temperature and the
// supply voltages are available as registers at every step of the sweep (brief 304). Raw 16-bit register values; the host converts:
// temperature in C = (code / 65536) * 503.975 - 273.15 with code = raw[15:0]; supply in V = code / 65536 * 3.0 (UG480, transfer functions).
// Addresses read in turn: 0x00 temperature, 0x01 VCCINT, 0x02 VCCAUX. The default mode converts these continuously without configuration.

module m6_xadc (
    input  logic        clk,        // DCLK, 100 MHz (the XADC's ADC clock is DCLK / 8 by default: 12.5 MHz)
    input  logic        rst,
    output logic [15:0] temp_raw,
    output logic [15:0] vccint_raw,
    output logic [15:0] vccaux_raw
);
    logic [6:0]  daddr;
    logic        den;
    logic [15:0] dout;
    logic        drdy;
    logic [11:0] tick;
    logic [1:0]  sel;
    logic        wait_r;

    XADC #(.INIT_40(16'h0000), .INIT_41(16'h0000), .INIT_42(16'h0800)) u_xadc (
        .DCLK(clk), .DADDR(daddr), .DEN(den), .DWE(1'b0), .DI(16'h0000), .DO(dout), .DRDY(drdy), .RESET(1'b0),
        .CONVST(1'b0), .CONVSTCLK(1'b0), .VP(1'b0), .VN(1'b0), .VAUXP(16'h0000), .VAUXN(16'h0000),
        .ALM(), .BUSY(), .CHANNEL(), .EOC(), .EOS(), .JTAGBUSY(), .JTAGLOCKED(), .JTAGMODIFIED(), .MUXADDR(), .OT());

    always_ff @(posedge clk) begin
        den <= 1'b0;
        if (rst) begin
            tick <= '0; sel <= '0; wait_r <= 1'b0; daddr <= '0; temp_raw <= '0; vccint_raw <= '0; vccaux_raw <= '0;
        end else if (wait_r) begin
            if (drdy) begin
                wait_r <= 1'b0;
                case (sel)
                    2'd0: temp_raw   <= dout;
                    2'd1: vccint_raw <= dout;
                    default: vccaux_raw <= dout;
                endcase
                sel <= (sel == 2'd2) ? 2'd0 : sel + 2'd1;
            end
        end else begin
            tick <= tick + 12'd1;
            if (tick == '1) begin daddr <= {5'd0, sel}; den <= 1'b1; wait_r <= 1'b1; end
        end
    end
endmodule
