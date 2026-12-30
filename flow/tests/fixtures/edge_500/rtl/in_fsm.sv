// in_fsm: a start contact on a connector starts a small state machine. FAULT: the state machine reads the pin itself.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic JB1, output logic [3:0] LED);
  logic rst;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  logic go;
`ifdef FAULT
  assign go = JB1;
`else
  sync2 u_s (.clk(CLK100MHZ), .rst(rst), .d(JB1), .q(go));
`endif
  typedef enum logic [1:0] {IDLE, RUN, HOLD, DONE} st_t;
  st_t st;
  logic [7:0] n;
  always_ff @(posedge CLK100MHZ) begin
    if (rst) begin st <= IDLE; n <= '0; end
    else case (st)
      IDLE: if (go) begin st <= RUN; n <= 8'd1; end
      RUN:  begin n <= n + 8'd1; if (n == 8'd200) st <= go ? HOLD : DONE; end
      HOLD: if (!go) st <= DONE;
      default: st <= IDLE;
    endcase
  end
  assign LED = {st, |n, go & (st == RUN)};
endmodule
