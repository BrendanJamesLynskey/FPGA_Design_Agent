module top(input logic CLK100MHZ, input logic CPU_RESETN, output wire wr_n, output logic [3:0] dat);
 logic [3:0] s; logic r,w;
 always_ff @(posedge CLK100MHZ) begin r<=~CPU_RESETN; if(r) begin s<='0; w<=1; dat<='0; end else begin s<=s+1'b1; w<=1'b1; if(s==0) dat<=dat+1'b1; end end
 assign wr_n=!(s==4'd6||s==4'd7);
endmodule
