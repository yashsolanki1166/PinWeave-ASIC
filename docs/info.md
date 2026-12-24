## How it works

PinWeave is a programmable digital GPIO timing engine. A host writes 24-bit instructions into a 128-word program store and starts execution. Its 24 operations include masked GPIO data/direction changes, atomic open-drain drive/release, input sampling, delay, pin-match wait, byte arithmetic and branches. The protocol is implemented in the loaded firmware, not in fixed circuits.

The clock is designed for a 50 MHz target (pending physical timing verification).

## How to test

Assert reset, select the design, start the external clock, and serially load six least-significant-first nibbles per instruction using dedicated input pins ui[3:0], strobe ui[4] and load mode ui[5]. Hold each strobe level and nibble for at least four clocks. Finish by dropping load mode to run. Use ui[6] to observe status (bit 0 running, 1 loading, 2 done, 3 fault), ui[7] to observe loaded length, or both low to read the result latch.

Compile example assembly using tools/assemble.py. The examples demonstrate UART, SPI modes 0–3, I²C open-drain controller transactions, and a custom pulse waveform. See the repository README and docs/architecture.md for full instructions.

## External hardware

A Tiny Tapeout demo board or compatible external synchronous host is required to load programs and supply the clock. For I²C, use external pull-ups on SDA/SCL. UART and SPI use compatible logic-level peripherals and common ground; use level shifting or transceivers if required. No analog peripherals are integrated.
