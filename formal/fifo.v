// Independent shift queue vs ring implementation, arbitrary requests and bytes.
module fifo_proof(input clk, clear, push, pop, input [7:0] data);
    wire [7:0] out;
    wire full,empty;
    pw_fifo dut(clk,clear,push,data,pop,out,full,empty);
    reg started = 0;
    reg [3:0] valid;
    reg [31:0] expected;
    wire take = pop && valid[0];
    wire put = push && !valid[3];
    wire [3:0] remaining = take ? valid >> 1 : valid;
    wire [31:0] shifted = take ? expected >> 8 : expected;
    always @(posedge clk) begin
        if (!started) assume(clear);
        started <= 1;
        if (started) begin
            assert(empty == !valid[0]);
            assert(full == valid[3]);
            if (valid[0]) assert(out == expected[7:0]);
        end
        if (clear) begin valid <= 0; expected <= 0; end
        else begin
            valid <= put ? {remaining[2:0],1'b1} : remaining;
            expected <= shifted;
            if (put) case (remaining)
                0: expected[7:0] <= data;
                1: expected[15:8] <= data;
                3: expected[23:16] <= data;
                7: expected[31:24] <= data;
                default: assert(0);
            endcase
        end
    end
endmodule
