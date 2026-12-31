// Brief 519: one signal used at both levels. ok_*: a measured level (a warning); every other module holds a real reset, or something that is not shown to be none.
// The modules have the same frame, so that each differs from the right one in the point its name says. `lvl` is nowhere called a reset.
`define HEAD(NAME) module NAME (input logic clk, input logic pin, input logic other, input logic [7:0] d, output logic [7:0] q, output logic hit); \
    (* ASYNC_REG = "TRUE" *) logic [1:0] s = '0; logic [5:0] up = '0, dn = '0; logic armed = 1'b0; \
    wire lvl = s[1]; wire up_full = up == 6'd40; wire dn_full = dn == 6'd50; \
    always_ff @(posedge clk) s <= {s[0], pin};
`define UP always_ff @(posedge clk) if (!lvl) up <= '0; else if (!up_full) up <= up + 1'b1;
`define DN always_ff @(posedge clk) if (lvl) dn <= '0; else if (!dn_full) dn <= dn + 1'b1;
`define USE always_ff @(posedge clk) begin hit <= armed && up_full; if (armed && up_full) armed <= 1'b0; else if (dn_full && !lvl) armed <= 1'b1; end

`HEAD(ok_level) `UP `DN `USE
    always_ff @(posedge clk) q <= d;
endmodule
// the level also clears the design's own state at one level: a reset
`HEAD(f_state) `UP `DN `USE
    always_ff @(posedge clk) if (!lvl) q <= '0; else q <= q + d;
endmodule
// a reset for one word at each level, but the words are data, not stopwatches
`HEAD(f_words) `USE
    always_ff @(posedge clk) if (!lvl) up <= '0; else if (other) up <= d[5:0];
    always_ff @(posedge clk) if (lvl) dn <= '0; else if (!dn_full) dn <= dn + 1'b1;
    always_ff @(posedge clk) q <= d;
endmodule
// a free counter is cleared: it measures nothing
`HEAD(f_free) `DN `USE
    always_ff @(posedge clk) if (!lvl) up <= '0; else up <= up + 1'b1;
    always_ff @(posedge clk) q <= d;
endmodule
// the reset is folded into another register's own logic
`HEAD(f_folded) `UP `DN `USE
    always_ff @(posedge clk) if (!lvl || other) q <= '0; else q <= d;
endmodule
// nothing reads the level: two groups of registers are cleared, one of them all the time
`HEAD(f_unread) `UP `DN
    always_ff @(posedge clk) begin hit <= up_full && dn_full; q <= d; end
endmodule
// the signal leaves the module
`HEAD(f_leaves) `UP `DN `USE
    assign q = {7'b0, lvl};
endmodule
// the signal is made by logic: what it is cannot be seen here
module f_made (input logic clk, input logic pin, input logic other, input logic [7:0] d, output logic [7:0] q, output logic hit);
    logic lvl = 1'b0; logic [5:0] up = '0, dn = '0; logic armed = 1'b0;
    wire up_full = up == 6'd40; wire dn_full = dn == 6'd50;
    always_ff @(posedge clk) lvl <= pin && other;
    `UP `DN `USE
    always_ff @(posedge clk) q <= d;
endmodule
// asynchronous controls at both levels
`HEAD(f_async) `USE
    always_ff @(posedge clk or negedge lvl) if (!lvl) up <= '0; else if (!up_full) up <= up + 1'b1;
    always_ff @(posedge clk or posedge lvl) if (lvl) dn <= '0; else if (!dn_full) dn <= dn + 1'b1;
    always_ff @(posedge clk) q <= d;
endmodule
// the fix the message gives: the inverse in a register of its own, so each signal is used at one level
`HEAD(ok_fixed) `UP `USE
    logic lvl_n = 1'b1;
    always_ff @(posedge clk) lvl_n <= !lvl;
    always_ff @(posedge clk) if (!lvl_n) dn <= '0; else if (!dn_full) dn <= dn + 1'b1;
    always_ff @(posedge clk) q <= d;
endmodule
