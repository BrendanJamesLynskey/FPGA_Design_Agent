`default_nettype none
module pins_top (
    input  wire logic CLK100MHZ,
    input  wire logic CPU_RESETN,
    output logic [3:0] LED,
    input  wire logic btn,
    input  wire logic adc_sdata,
    output logic adc_cs_n,
    output logic adc_sclk
);
    logic rst;
    reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
    logic go;
    sync2 u_btn (.clk(CLK100MHZ), .rst(rst), .d(btn), .q(go));
    logic pin_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SRC_INPUT_REG(0)) u_cdc (.src_clk(1'b0), .src_in(adc_sdata), .dest_clk(CLK100MHZ), .dest_out(pin_s));
    typedef enum logic [1:0] {S_IDLE, S_LO, S_HI} st_t;
    st_t st, nx;
    logic [1:0] tmr;
    logic [3:0] bits;
    logic [11:0] word;
    logic take;
    wire tick = (tmr == 2'd2);
    always_comb begin
        nx = st; take = 1'b0;
        unique case (st)
            S_IDLE: if (go) nx = S_LO;
            S_LO:   if (tick) begin nx = S_HI; take = 1'b1; end
            S_HI:   if (tick) nx = (bits == 4'd12) ? S_IDLE : S_LO;
            default: nx = S_IDLE;
        endcase
    end
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            st <= S_IDLE; tmr <= '0; bits <= '0; word <= '0; adc_sclk <= 1'b1; adc_cs_n <= 1'b1;
        end else begin
            st <= nx;
            tmr <= (st == S_IDLE || tick) ? 2'd0 : tmr + 2'd1;
            adc_cs_n <= (nx == S_IDLE);
            adc_sclk <= (nx != S_LO);
            if (st == S_IDLE) bits <= '0;
            if (take) begin word <= {word[10:0], pin_s}; bits <= bits + 4'd1; end
        end
    end
    assign LED = word[11:8];
endmodule
`default_nettype wire
