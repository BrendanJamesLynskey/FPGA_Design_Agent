module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  inout  wire  ow_dq
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic [9:0] us;
  logic [2:0] bitn;
  logic [7:0] cmd;
  always_ff @(posedge clk)
    if (rst) begin us <= '0; bitn <= '0; cmd <= 8'h44; end
    else begin
      us <= (us == 10'd699) ? 10'd0 : us + 10'd1;
      if (us == 10'd699) begin bitn <= bitn + 3'd1; cmd <= {cmd[0], cmd[7:1]}; end
    end
  logic low, boost;
  always_ff @(posedge clk) begin
    low   <= cmd[0] ? (us < 10'd60) : (us < 10'd600);
    boost <= cmd[0] && (us >= 10'd60) && (us < 10'd100);
  end
  wire din;
  IOBUF u_io (.IO(ow_dq), .I(boost), .T(~(low | boost)), .O(din));
  logic din_s;
  sync2 u_s (.clk(clk), .rst(rst), .d(din), .q(din_s));
  assign LED = {din_s, bitn};

endmodule
