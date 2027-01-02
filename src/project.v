// SPDX-License-Identifier: Apache-2.0
`default_nettype none
module tt_um_yash_pinweave (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input wire ena, clk, rst_n
);
    reg [7:0] host_meta, host_sync, pad_meta, pad_sync;
    wire reset = !rst_n || !ena;
    always @(posedge clk) begin
        if (reset) begin
            host_meta <= 0; host_sync <= 0;
            pad_meta <= 0; pad_sync <= 0;
        end else begin
            host_meta <= ui_in; host_sync <= host_meta;
            pad_meta <= uio_in; pad_sync <= pad_meta;
        end
    end

    wire [7:0] data0, data1, oe0, oe1, result0, result1, len0, len1;
    wire [7:0] tx0, tx1, rx0, rx1;
    wire run0, run1, done0, done1, fault0, fault1, load0, load1;
    wire push0, pop0, push1, pop1, full0, full1, empty0, empty1;
    wire sync0, sync1;
    wire busy_load = host_sync[5] || load0 || load1;
    wire collision = |(oe0 & oe1);
    reg conflict;
    always @(posedge clk) begin
        if (reset || busy_load) conflict <= 0;
        else if (collision) conflict <= 1;
    end
    wire abort_both = conflict || collision || fault0 || fault1;
    wire failed = abort_both && !busy_load;
    // A collision releases the entire bus, even if both requested values match.
    assign uio_oe = (reset || busy_load || abort_both) ? 8'b0 : (oe0 | oe1);
    assign uio_out = (data0 & ~oe1) | (data1 & oe1);
    wire [7:0] status = {2'b0, conflict, run1 && !failed,
        fault0 || fault1 || conflict, failed || (done0 && done1),
        load0 || load1, (run0 || run1) && !failed};
    assign uo_out = host_sync[7] ? (host_sync[6] ? len1 : len0) :
                    host_sync[6] ? status : (host_sync[0] ? result1 : result0);

    pw_fifo a_to_b(clk, reset || busy_load, push0, tx0, pop1, rx1, full0, empty1);
    pw_fifo b_to_a(clk, reset || busy_load, push1, tx1, pop0, rx0, full1, empty0);

    pw_engine #(.BANK(1'b0)) engine0 (
        .clk(clk), .reset(reset), .host_sync(host_sync), .pad_sync(pad_sync),
        .abort_both(abort_both), .pins(data0), .direction(oe0),
        .result(result0), .length(len0), .running(run0), .done(done0),
        .fault(fault0), .loading(load0), .push(push0), .pop(pop0),
        .tx(tx0), .rx(rx0), .full(full0), .empty(empty0),
        .at_sync(sync0), .peer_sync(sync1)
    );

    pw_engine #(.BANK(1'b1)) engine1 (
        .clk(clk), .reset(reset), .host_sync(host_sync), .pad_sync(pad_sync),
        .abort_both(abort_both), .pins(data1), .direction(oe1),
        .result(result1), .length(len1), .running(run1), .done(done1),
        .fault(fault1), .loading(load1), .push(push1), .pop(pop1),
        .tx(tx1), .rx(rx1), .full(full1), .empty(empty1),
        .at_sync(sync1), .peer_sync(sync0)
    );

endmodule

// Four entries. Full/empty are evaluated before the active edge.
// A blocked writer retries one cycle after a full queue is popped.
module pw_fifo(input wire clk, clear, push, input wire [7:0] din,
    input wire pop, output wire [7:0] dout, output wire full, empty);
    reg [7:0] queue [0:3];
    reg [1:0] rd, wr;
    reg [2:0] count;
    assign empty = count == 0;
    assign full = count == 4;
    assign dout = queue[rd];
    wire put = push && !full;
    wire take = pop && !empty;
    always @(posedge clk) begin
        if (clear) begin rd <= 0; wr <= 0; count <= 0; end
        else begin
            if (put) begin queue[wr] <= din; wr <= wr + 1'b1; end
            if (take) rd <= rd + 1'b1;
            case ({put,take})
                2'b10: count <= count + 1'b1;
                2'b01: count <= count - 1'b1;
                default: count <= count;
            endcase
        end
    end
endmodule

module pw_engine #(parameter BANK=1'b0) (
    input wire clk, reset, abort_both,
    input wire [7:0] host_sync, pad_sync,
    output reg [7:0] pins, direction, result, length,
    output reg loading, running, done, fault,
    output wire push, pop, at_sync, output wire [7:0] tx,
    input wire [7:0] rx, input wire full, empty, peer_sync
);
    // 128 x 24 writable instruction store. Never read an unloaded word.
    reg [23:0] mem [0:127];
    reg [23:0] ir, load_shift;
    reg [7:0] pc, return_pc;
    reg return_valid;
    reg [2:0] nibble;
    reg [7:0] regs [0:7];

    reg [15:0] delay_left;
    reg prev_strobe;
    localparam FETCH=2'd0, EXEC=2'd1, DELAY=2'd2;
    reg [1:0] state;
    wire mode = host_sync[5];
    wire strobe = host_sync[4] && !prev_strobe && (host_sync[6] == BANK);
    wire [4:0] op = ir[23:19];
    wire [2:0] a = ir[18:16];
    wire [7:0] mask = ir[15:8];
    wire [7:0] imm = ir[7:0];
    wire [15:0] arg = ir[15:0];
    wire issuing = running && state == EXEC && !mode && !abort_both;
    assign push = issuing && op == 24 && !full;
    assign pop = issuing && op == 25 && !empty;
    assign at_sync = issuing && op == 26;
    assign tx = regs[a];

    // Host holds nibble stable across synchronized rising strobe.
    // Memory is intentionally not reset: length is cleared on every load.
    always @(posedge clk) begin
        if (!reset) begin
            if (loading && mode && strobe && nibble == 3'd5 && length < 8'd128 && !fault)
                mem[length[6:0]] <= {host_sync[3:0],load_shift[23:4]};
            if (!loading && !mode && running && state == FETCH && pc < length)
                ir <= mem[pc[6:0]];
        end
    end

    integer i;
    always @(posedge clk) begin
        if (reset) begin
            prev_strobe <= 0;
            loading <= 0; running <= 0; done <= 0; fault <= 0;
            length <= 0; nibble <= 0; load_shift <= 0;
            pc <= 0; state <= FETCH; delay_left <= 0; return_pc <= 0; return_valid <= 0;
            pins <= 0; direction <= 0; result <= 0;
            for (i=0;i<8;i=i+1) regs[i] <= 0;
        end else begin
            prev_strobe <= host_sync[4];
            if (mode) begin
                if (!loading) begin
                    loading <= 1; running <= 0; done <= 0; fault <= 0;
                    length <= 0; nibble <= 0; load_shift <= 0;
                    pc <= 0; state <= FETCH; delay_left <= 0; return_pc <= 0; return_valid <= 0;
                    pins <= 0; direction <= 0; result <= 0;
                    for (i=0;i<8;i=i+1) regs[i] <= 0;
                end else if (strobe && !fault) begin
                    load_shift <= {host_sync[3:0],load_shift[23:4]};
                    if (nibble == 3'd5) begin
                        nibble <= 0;
                        if (length < 8'd128) length <= length + 1'b1;
                        else fault <= 1;
                    end else nibble <= nibble + 1'b1;
                end
            end else if (loading) begin
                loading <= 0;
                if (BANK && !fault && nibble == 0 && length == 0) begin
                    done <= 1; running <= 0;
                end else if (fault || nibble != 0 || length == 0) begin
                    fault <= 1; done <= 1; running <= 0; direction <= 0;
                end else begin
                    running <= 1; pc <= 0; state <= FETCH;
                end
            end else if (abort_both) begin
                running <= 0; done <= 1; direction <= 0;
            end else if (running) begin
                case (state)
                FETCH: begin
                    if (pc < length) state <= EXEC;
                    else begin fault <= 1; done <= 1; running <= 0; direction <= 0; end
                end
                EXEC: begin
                    // Unless overwritten, retire and fetch next instruction.
                    pc <= pc + 1'b1;
                    state <= FETCH;
                    case (op)
                    5'd0: begin running <= 0; done <= 1; end // HALT holds outputs
                    5'd1: ; // NOP
                    5'd2: pins <= (pins & ~mask) | (imm & mask); // DRIVE
                    5'd3: direction <= (direction & ~mask) | (imm & mask); // DIR
                    5'd4: begin // OD: atomic low or high-Z, no driven high
                        pins <= pins & ~mask;
                        direction <= (direction & ~mask) | (~imm & mask);
                    end
                    5'd5: if (arg != 0) begin delay_left <= arg; state <= DELAY; end
                    5'd6: regs[a] <= imm; // MOVI
                    5'd7: regs[a] <= pad_sync; // IN
                    5'd8: result <= regs[a]; // EMIT
                    5'd9: regs[a] <= regs[a] & imm;
                    5'd10: regs[a] <= regs[a] | imm;
                    5'd11: regs[a] <= regs[a] ^ imm;
                    5'd12: regs[a] <= regs[a] << imm[2:0];
                    5'd13: regs[a] <= regs[a] >> imm[2:0];
                    5'd14: regs[a] <= regs[a] + imm;
                    5'd15: regs[a] <= regs[a] | regs[imm[2:0]];
                    5'd16: pc <= imm; // JMP
                    5'd17: if (regs[a] != 0) pc <= imm; // JNZ
                    5'd18: if (regs[a] == 0) pc <= imm; // JZ
                    5'd19: if ((pad_sync & mask) != (imm & mask)) begin
                        pc <= pc; state <= EXEC; // WAITPIN polls every cycle
                    end
                    5'd20: pins <= (pins & ~mask) | (regs[a] & mask); // WRITE
                    5'd21: regs[a] <= host_sync; // HOST: read synchronized dedicated inputs
                    5'd22: regs[a] <= regs[a] & regs[imm[2:0]];
                    5'd23: regs[a] <= regs[a] ^ regs[imm[2:0]];
                    5'd24: if (full) begin pc <= pc; state <= EXEC; end
                    5'd25: if (empty) begin pc <= pc; state <= EXEC; end
                           else regs[a] <= rx;
                    5'd26: if (!peer_sync) begin pc <= pc; state <= EXEC; end
                    5'd27: begin // LOOP decrements first, zero initial count means 256
                        regs[a] <= regs[a] - 1'b1;
                        if (regs[a] != 1) pc <= imm;
                    end
                    5'd28: if (return_valid) begin fault <= 1; done <= 1; running <= 0; direction <= 0; end
                           else begin return_pc <= pc + 1'b1; return_valid <= 1; pc <= imm; end
                    5'd29: if (!return_valid) begin fault <= 1; done <= 1; running <= 0; direction <= 0; end
                           else begin pc <= return_pc; return_valid <= 0; end
                    5'd30: regs[a] <= {5'b0,peer_sync,full,empty};
                    default: begin fault <= 1; done <= 1; running <= 0; direction <= 0; end
                    endcase
                end
                DELAY: begin
                    if (delay_left == 16'd1) begin delay_left <= 0; state <= FETCH; end
                    else delay_left <= delay_left - 1'b1;
                end
                default: begin fault <= 1; done <= 1; running <= 0; direction <= 0; end
                endcase
            end
        end
    end
endmodule
`default_nettype wire
