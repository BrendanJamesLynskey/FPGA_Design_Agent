// f13_init_async_clear_top.sv: brief 368 seeded fault. a register initialised to 1 with an asynchronous clear.
module f13_init_async_clear_top (
    input  logic       MAX10_CLK1_50,
    input  logic [1:0] KEY,
    output logic [1:0] LEDR
);
    logic r1, r2;                                   // reset synchroniser: asynchronous assert, synchronous release
    always_ff @(posedge MAX10_CLK1_50 or negedge KEY[0]) begin
        if (!KEY[0]) begin r1 <= 1'b1; r2 <= 1'b1; end
        else         begin r1 <= 1'b0; r2 <= r1;   end
    end
    logic armed = 1'b1;                             // meant to start at 1, and also cleared to 0 asynchronously
    logic [22:0] c = '0;
    always_ff @(posedge MAX10_CLK1_50 or posedge r2) begin
        if (r2) begin armed <= 1'b0; c <= '0; end
        else begin
            c <= c + 1'b1;
            if (c == '1) armed <= ~armed;
        end
    end
    assign LEDR = {c[22], armed};
endmodule
