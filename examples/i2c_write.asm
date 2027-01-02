; 7-bit address 0x50 plus two illustrative bytes. Use a test target.
; SDA=0 SCL=1. Abort on NACK. EMIT reports the latest ACK bit.
OD 3 3
WAITPIN 3 3
WAIT 250
OD 1 0
WAIT 250
OD 2 0
MOVI r0 0xa0
CALL send
JNZ r3 stop
MOVI r0 0x12
CALL send
JNZ r3 stop
MOVI r0 0x34
CALL send
stop: OD 1 0
WAIT 250
OD 2 2
WAITPIN 2 2
WAIT 250
OD 1 1
WAIT 250
HALT
send: MOVI r1 8
bit: MOVI r2 0
OR r2 r0
ANDI r2 128
JZ r2 zero
OD 1 1
JMP high
zero: OD 1 0
high: WAIT 250
OD 2 2
WAITPIN 2 2
WAIT 250
OD 2 0
SHL r0 1
LOOP r1 bit
OD 1 1
WAIT 250
OD 2 2
WAITPIN 2 2
WAIT 250
IN r3
ANDI r3 1
EMIT r3
OD 2 0
RET
