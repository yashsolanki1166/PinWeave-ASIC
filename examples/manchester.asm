; GPIO6, MSB first. One = low/high, zero = high/low. 25 clocks per half.
MOVI r0 0x96
MOVI r1 8
DIR 64 64
bit: MOVI r2 0
OR r2 r0
SHR r2 1
XORI r2 64
WRITE r2 64
WAIT 19
XORI r2 64
WRITE r2 64
WAIT 9
SHL r0 1
LOOP r1 bit
WAIT 10
DIR 64 0
HALT
