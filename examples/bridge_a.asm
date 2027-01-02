; Receive four 115200 baud 8N1 frames on GPIO0. Reject bad stops.
MOVI r7 4
frame: WAITPIN 1 1
WAITPIN 1 0
WAIT 647
MOVI r2 8
bit: IN r0
ANDI r0 1
SHL r0 7
SHR r1 1
OR r1 r0
WAIT 420
LOOP r2 bit
IN r0
ANDI r0 1
JZ r0 frame
PUSH r1
EMIT r1
LOOP r7 frame
HALT
