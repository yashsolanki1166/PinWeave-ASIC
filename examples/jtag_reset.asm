; TCK=4 TMS=5. Five high-TMS clocks reset TAP, low enters Run-Test/Idle.
DRIVE 48 32
DIR 48 48
MOVI r0 5
again: CALL tick
LOOP r0 again
DRIVE 32 0
CALL tick
HALT
tick: WAIT 20
DRIVE 16 16
WAIT 20
DRIVE 16 0
RET
