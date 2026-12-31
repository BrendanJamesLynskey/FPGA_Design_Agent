module top(input logic CLK100MHZ, input logic CPU_RESETN, inout wire sda, output wire scl, output logic seen);
 logic [11:0] c; logic [8:0] sh; logic oe,r;
 always_ff @(posedge CLK100MHZ) begin r<=~CPU_RESETN; if(r) begin c<='0; sh<=9'h1A5; oe<=0; seen<=0; end else begin c<=c+1'b1; if(&c) begin sh<={sh[7:0],sh[8]}; oe<=1'b1; end seen<=sda; end end
 logic lo; always_ff @(posedge CLK100MHZ) if(r) lo<=0; else lo<=(c[11:10]==2'b00);
 assign scl=lo?1'b0:1'bz;
 assign sda=(oe&&!sh[8])?1'b0:1'bz;
endmodule
