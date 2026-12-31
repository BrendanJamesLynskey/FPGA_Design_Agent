module top(input logic CLK100MHZ, input logic CPU_RESETN, input logic miso, output logic sck, output logic csn, output logic [7:0] word);
 localparam int H=50;
 typedef enum logic [1:0] {IDLE,LOW,HIGH,DONE} st_t; st_t st,nx;
 logic [9:0] t; logic [2:0] b; logic [7:0] sr; logic [7:0] gap; logic m1,m2,rst1,rst;
 always_ff @(posedge CLK100MHZ) begin rst1<=~CPU_RESETN; rst<=rst1; m1<=miso; m2<=m1; end
 wire tick=(t==H-1);
 always_comb begin nx=st; case(st) IDLE: if(&gap) nx=LOW; LOW: if(tick) nx=HIGH; HIGH: if(tick) nx=(b==3'd7)?DONE:LOW; DONE: nx=IDLE; endcase end
 always_ff @(posedge CLK100MHZ) if(rst) begin st<=IDLE; t<='0; b<='0; sr<='0; gap<='0; sck<=0; csn<=1; word<='0; end else begin
  st<=nx; t<=(st!=nx||tick)?'0:t+1'b1; gap<=(st==IDLE)?gap+1'b1:'0;
  sck<=(nx==HIGH); csn<=!(nx==LOW||nx==HIGH);
  if(st==LOW&&tick) sr<={sr[6:0],m2};
  if(st==HIGH&&tick) b<=b+1'b1; if(st==DONE) word<=sr; end
endmodule
