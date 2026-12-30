module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  input  logic  flash_so,
  output logic  flash_sck,
  output logic  flash_cs_n
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic [3:0] c;
  wire en = (c == 4'd9);
  always_ff @(posedge clk) if (rst || en) c <= '0; else c <= c + 4'd1;
  typedef enum logic [1:0] {S_IDLE, S_LOW, S_HIGH, S_END} s_t;
  s_t s;
  logic [2:0] n;
  logic samp;
  always_ff @(posedge clk)
    if (rst) begin s <= S_IDLE; flash_sck <= 1'b1; flash_cs_n <= 1'b1; n <= '0; end
    else if (en) case (s)
      S_IDLE: begin flash_cs_n <= 1'b0; n <= '0; s <= S_LOW; end
      S_LOW:  begin flash_sck <= 1'b0; s <= S_HIGH; end
      S_HIGH: begin flash_sck <= 1'b1; n <= n + 3'd1; s <= (n == 3'd7) ? S_END : S_LOW; end
      S_END:  begin flash_cs_n <= 1'b1; s <= S_IDLE; end
    endcase
  assign samp = en && (s == S_HIGH);
  logic so_s;
  sync2 u_s (.clk(clk), .rst(rst), .d(flash_so), .q(so_s));
  logic [7:0] sh;
  always_ff @(posedge clk) if (samp) sh <= {sh[6:0], so_s};
  assign LED = sh[3:0];

endmodule
