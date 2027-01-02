# PinWeave V2 — dual programmable GPIO engines

**Author:** Yash Solanki  
**Target:** Tiny Tapeout IHP CMOS5L, 130 nm, 8×4 tiles  
**Design clock target:** 50 MHz  
**Development branch.** Two independently loaded programs exchange bytes over two four-entry FIFOs. In the [UART-to-SPI demo](docs/dual.md), engine A receives four UART frames and engine B clocks the bytes out under one chip select. The same silicon can instead run PWM alongside JTAG TAP reset.

[First V2 RTL regression](https://github.com/yashsolanki1166/PinWeave-ASIC/actions/runs/53307466275) passed seven tests. Check [branch CI](https://github.com/yashsolanki1166/PinWeave-ASIC/actions?query=branch%3Adevelopment-v2) for subsequent tests and physical results. The V1 measurements below apply only to V1.

## Verified V1 baseline

The baseline design (commit [`b1a844d`](https://github.com/yashsolanki1166/PinWeave-ASIC/commit/b1a844d3f15070cae19d5b44a2709f28731047a7)) completed the Tiny Tapeout IHP CMOS5L flow on 24 December 2026. The following results are recorded in GitHub Actions:

| Check | Result | Evidence |
|---|---|---|
| Python firmware/ISA model regression and RTL simulation (Icarus Verilog + cocotb) | Passed | [Test workflow](https://github.com/yashsolanki1166/PinWeave-ASIC/actions/runs/51530604899) |
| RTL-to-GDSII physical implementation | Passed | [GDS workflow](https://github.com/yashsolanki1166/PinWeave-ASIC/actions/runs/51530604832) |
| Functional gate-level simulation | Passed | [GDS workflow](https://github.com/yashsolanki1166/PinWeave-ASIC/actions/runs/51530604832) |
| Tiny Tapeout precheck | Passed | [GDS workflow](https://github.com/yashsolanki1166/PinWeave-ASIC/actions/runs/51530604832) |

The GDS workflow includes the layout render, implementation logs, gate-level test results, precheck reports and submission package. These are pre-silicon results at the verified baseline revision, not measurements from fabricated hardware. See the [submission checklist](docs/submission.md) for the remaining review steps.

## V2 architecture

```text
       Host nibble bus + bank select
               |             |
        128 × 24 A       128 × 24 B
               |             |
        Engine A  --4 B--> Engine B
        8 × 8 reg <--4 B-- 8 × 8 reg
               |             |
            GPIO ownership check
                       |
                 8 shared pads
```

See [dual programming guide](docs/dual.md) for the 31-opcode ISA, timing, abort behavior, bank selection and wiring.

## Demonstrations included

| Example firmware | Function | Nominal target at 50 MHz |
|---|---|---|
| uart_tx | One 8N1 frame, selectable byte | 115200 baud (434 cycles/bit) |
| uart_rx | Receive one 8N1 frame, readable byte | 115200 baud |
| spi_mode0–3 | One full-duplex byte, chip select, all four modes | 1 MHz SCLK |
| i2c_address | START, one address/write byte, ACK/NACK and STOP, clock stretching | approximately 100 kHz; slightly slower from instruction overhead |
| pulse | Nonstandard pulse-width telemetry, selectable byte | 12/24-cycle high pulses |

The original single-bank examples are deliberately small demonstrations, not complete protocol stacks. UART RX has no FIFO or framing-error flag; the address-only I²C demo omits arbitration and a timeout; SPI examples transfer a single byte. Firmware developers can implement additional patterns within the available memory and timing budget.

## Quick start

No Python dependencies are required for assembling and testing the instruction-level model:

```sh
python tools/check_model.py
python tools/programs.py uart --byte 0x55 -o my_uart.asm
python tools/assemble.py my_uart.asm -o my_uart.hex
python tools/assemble.py my_uart.asm --format nibbles
```

For actual RTL testing, install Icarus Verilog and use a Python virtual environment:

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r test/requirements.txt
cd test
make
python -m cocotb_tools.check_results results.xml
```

On Windows, WSL is recommended for the HDL flow. The CI workflows are inherited from the official Tiny Tapeout IHP template, pinned here to the source revision listed below. The GDS action targets `ihp-sg13cmos5l` and includes precheck and gate-level simulation. A public GitHub repository is needed to run the official competition flow.

## Documentation

- [Instruction set, timing and loader](docs/architecture.md)
- [Verification methodology and local model regression](docs/verification.md)
- [Tiny Tapeout datasheet](docs/info.md)
- [Submission checklist / write-up](docs/submission.md)
- [Open-source license](LICENSE)

**Competition status:** PinWeave is a pre-silicon design candidate with successful baseline CI validation. The final competition submission, selection and fabrication are separate milestones; none is claimed here.

Template: https://github.com/TinyTapeout/ttihp-verilog-template  
Source revision: `3b87b05b738e62103995470f655c4d218d6407fb`. Apache-2.0 license retained.  
Competition: https://tinytapeout.com/competitions/jane-street-tt-protocol-emulator/  
AI disclosure: OpenAI ChatGPT assisted in generating the RTL, tools, examples, verification code and documentation. Review independently before submission.
