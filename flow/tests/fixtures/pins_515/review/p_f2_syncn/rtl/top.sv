`default_nettype none
module pins_top (
    input  wire logic CLK100MHZ,
    input  wire logic CPU_RESETN,
    output logic [3:0] LED,
    input  wire logic btn,
    output logic dac_sync_n,
    output logic dac_sclk,
    output logic dac_din
);
    logic rst;
    reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
    logic go;
    sync2 u_btn (.clk(CLK100MHZ), .rst(rst), .d(btn), .q(go));
    localparam logic [1:0] IDLE = 2'd0, LOAD = 2'd1, SHIFT = 2'd2, HOLD = 2'd3;
    logic [1:0] state;
    logic [2:0] div;
    logic [4:0] n;
    logic [31:0] sr;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            state <= IDLE; div <= '0; n <= '0; sr <= '0; dac_sclk <= 1'b1;
        end else begin
            case (state)
                IDLE:  if (go) state <= LOAD;
                LOAD:  begin sr <= {8'h03, 4'h0, n, 15'h0}; div <= '0; n <= '0; state <= SHIFT; end
                SHIFT: begin
                    div <= div + 3'd1;
                    if (div == 3'd3) dac_sclk <= 1'b0;
                    if (div == 3'd7) begin
                        dac_sclk <= 1'b1;
                        sr <= {sr[30:0], 1'b0};
                        n <= n + 5'd1;
                        if (n == 5'd31) state <= HOLD;
                    end
                end
                HOLD:  state <= IDLE;
            endcase
        end
    end
    assign dac_sync_n = (state == IDLE) || (state == HOLD);
    assign dac_din = sr[31];
    assign LED = {2'b0, state};
endmodule
`default_nettype wire
