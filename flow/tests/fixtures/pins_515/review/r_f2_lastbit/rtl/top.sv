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
    typedef enum logic [1:0] {IDLE, LOW, HIGH, DONE} st_t;
    st_t st;
    logic [1:0]  cnt;
    logic [4:0]  nbit;
    logic [31:0] sh;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            st <= IDLE; cnt <= '0; nbit <= '0; sh <= '0; adc_sclk <= 1'b0; adc_cs_n <= 1'b1;
        end else begin
            case (st)
                IDLE: begin
                    cnt <= '0; nbit <= '0;
                    if (go) begin adc_cs_n <= 1'b0; st <= LOW; end
                end
                LOW: begin
                    cnt <= cnt + 2'd1;
                    if (cnt == 2'd3) begin
                        adc_sclk <= 1'b1;
                        sh <= {sh[30:0], adc_sdata};
                        st <= HIGH;
                    end
                end
                HIGH: begin
                    cnt <= cnt + 2'd1;
                    if (cnt == 2'd3) begin
                        adc_sclk <= 1'b0;
                        nbit <= nbit + 5'd1;
                        st <= (nbit == 5'd30) ? DONE : LOW;
                    end
                end
                DONE: begin
                    sh <= {sh[30:0], adc_sdata};
                    adc_cs_n <= 1'b1;
                    st <= IDLE;
                end
            endcase
        end
    end
    assign LED = sh[3:0] ^ sh[31:28];
endmodule
`default_nettype wire
