module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  input  logic  adc_sdata,
  output logic  adc_sclk,
  output logic  adc_cs_n
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic [1:0] div;
  logic tick;
  always_ff @(posedge clk) if (rst) div <= '0; else div <= div + 2'd1;
  assign tick = (div == 2'd3);

  typedef enum logic [1:0] {IDLE, LEAD, XFER, TAIL} st_t;
  st_t st, st_n;
  logic sclk_n, cs_n_n, shift_en;
  logic [3:0] nbit, nbit_n;
  always_comb begin
    st_n = st; sclk_n = adc_sclk; cs_n_n = adc_cs_n; nbit_n = nbit; shift_en = 1'b0;
    if (tick) case (st)
      IDLE: begin cs_n_n = 1'b0; st_n = LEAD; end
      LEAD: begin nbit_n = '0; st_n = XFER; end
      XFER: begin
        sclk_n = ~adc_sclk;
        if (!adc_sclk) shift_en = 1'b1;            // rising edge: take the bit
        else begin
          nbit_n = nbit + 4'd1;
          if (nbit == 4'd11) st_n = TAIL;
        end
      end
      TAIL: begin cs_n_n = 1'b1; st_n = IDLE; end
    endcase
  end
  always_ff @(posedge clk)
    if (rst) begin st <= IDLE; adc_sclk <= 1'b0; adc_cs_n <= 1'b1; nbit <= '0; end
    else     begin st <= st_n; adc_sclk <= sclk_n; adc_cs_n <= cs_n_n; nbit <= nbit_n; end

  logic sd_s;
  sync2 u_s (.clk(clk), .rst(rst), .d(adc_sdata), .q(sd_s));
  logic [11:0] sh;
  always_ff @(posedge clk) if (shift_en) sh <= {sh[10:0], sd_s};
  assign LED = sh[11:8];

endmodule
