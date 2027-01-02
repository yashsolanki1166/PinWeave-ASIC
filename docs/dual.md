# PinWeave V2 programming guide

## A bridge you can test at the pins

Load bridge_a into A and bridge_b into B. At a 50 MHz clock, send four 8N1 frames to GPIO0 at 115200 baud. B emits the same four bytes MSB-first on GPIO2. Observe a mode-0 clock on GPIO1 and one active-low select on GPIO3. The example keeps CS asserted across idle gaps, so choose a target that allows pauses. The four frames 00 96 FF 53 exercise both bit orders, constant levels and transitions. Each frame is captured by firmware and forwarded through the A-to-B queue. No host transfer occurs between bytes. Both result latches end at 0x53.

A samples every 434 cycles. B uses 25 cycles per half-period inside each byte. Its 50-clock bit period includes the shift, counter branch and four data preparation instructions. At byte boundaries B blocks on POP until A sends the next byte. A drops frames with a low stop bit. With fewer than four valid frames the program will keep waiting until reloaded. The bridge is transmit-only on SPI and has no external host FIFO.

## Loading and readback

The original single-image loader still works. For two programs use tools/load_host.py and its load_pair function. Select the bank with ui6 while ui5 is high and hold the selection steady throughout each six-nibble word. Keep ui4 low while changing bank. Both banks are cleared logically on entry, and a single falling edge of ui5 launches both. A must contain 1–128 words. B may have 0–128 words. Empty B stays inactive. A partial word, overflow, or empty A stops both engines. The host must hold each strobe level at least four clocks and keep data stable across the rising edge.

| ui value outside load mode | Output |
|---|---|
| 0x00 / 0x01 | A / B result |
| 0x40 | Aggregate status |
| 0x80 / 0xC0 | A / B committed length |

Status bits from low to high are any running, loading, both done or aborted, fault, B running, sticky pin collision, zero, zero. During loading read the lengths with 0xA0 and 0xE0. Allow four clocks after changing the selector. Host input instructions see these control bits too.

## Independent execution

Both engines have 128 × 24 bits of program memory, eight byte registers, independent delay timers and one return slot each. They share synchronized GPIO inputs. Either engine can drive any subset of the eight pads. A HALT retains the corresponding output enables. Claiming the same output twice disables the whole bus and latches a fault, even when both data values match. Coordinate ownership before handoff. The logical conflict check does not guarantee glitch-free external bus handover. Use separate pins or an explicit release and barrier. A load or reset clears both queues and the fault.

## ISA extension

The base opcodes 0–23 retain the encoding in architecture.md. Use the same assembler for both banks. A blocked instruction retries every cycle.

| Opcode | Instruction | Semantics |
|---|---|---|
| 24 | PUSH rN | Send to peer, stall while four entries are occupied |
| 25 | POP rN | Receive oldest byte, stall while empty |
| 26 | SYNC | Retire when both engines are at the barrier |
| 27 | LOOP rN,label | Decrement modulo 256 and branch if nonzero |
| 28 | CALL label | Save PC+1, jump, fault on nested call |
| 29 | RET | Return and clear slot, fault if no outstanding call |
| 30 | FLAGS rN | Bits 0, 1, 2 indicate incoming empty, outgoing full, peer at SYNC |
| 31 | Reserved | Fault and release all pins |

Queue decisions use the pre-edge occupancy. A push into an empty FIFO becomes readable on the next edge. A full queue must first lose an entry before a blocked push retires. Firmware can deadlock if both programs wait for data or a missing peer. Use FLAGS and a bounded LOOP for polling, or enter load mode to abort. There is no automatic watchdog.

## Other examples

- pwm and jtag_reset run together on GPIO7 and GPIO4–5. Expect a 250 kHz output at 25% duty and five TMS-high TCK rising edges followed by one low-TMS edge. This is TAP reset and idle entry only.
- manchester sends 0x96 MSB first on GPIO6. One is low/high and zero is high/low, each half lasting 25 clocks.
- i2c_write uses GPIO0 and GPIO1 with external pull-ups. It addresses 0x50 and writes 0x12 and 0x34, stopping early on NACK. Use a simulated or disposable test target, since a real peripheral may change state. Reads and multi-controller arbitration are outside this demo.
