#!/usr/bin/env python3
"""PinWeave two-pass assembler, standard library only."""
from pathlib import Path
import argparse
OPS = dict(zip("HALT NOP DRIVE DIR OD WAIT MOVI IN EMIT ANDI ORI XORI SHL SHR ADDI OR JMP JNZ JZ WAITPIN WRITE HOST AND XOR PUSH POP SYNC LOOP CALL RET FLAGS".split(), range(31)))
NONE = {"HALT","NOP","SYNC","RET"}
MASK = {"DRIVE","DIR","OD","WAITPIN"}
REG = {"IN","EMIT","HOST","PUSH","POP","FLAGS"}
REGIMM = {"MOVI","ANDI","ORI","XORI","SHL","SHR","ADDI","WRITE"}
REGREG = {"OR","AND","XOR"}
BRANCH = {"JMP","JNZ","JZ","LOOP","CALL"}

def assemble(source):
    labels, lines = {}, []
    for n,line in enumerate(source.splitlines(),1):
        line = line.split(';',1)[0].split('#',1)[0].strip()
        if not line: continue
        if ':' in line:
            label,line = (s.strip() for s in line.split(':',1))
            if not label.isidentifier() or label in labels:
                raise ValueError(f'line {n}: bad/duplicate label {label}')
            labels[label] = len(lines)
        if line: lines.append((n,line.replace(',',' ').split()))
    if not 1 <= len(lines) <= 128: raise ValueError('program must contain 1..128 instructions')
    def num(s,limit=255):
        v = labels[s] if s in labels else int(s,0)
        if not 0 <= v <= limit: raise ValueError(f'out of range: {s}')
        return v
    def reg(s):
        if len(s)!=2 or s[0].lower()!='r' or s[1] not in '01234567':
            raise ValueError(f'invalid register {s}')
        return int(s[1])
    words=[]
    for n,parts in lines:
        op,*args=parts; op=op.upper()
        try:
            a=0; arg=0
            if op in NONE: assert len(args)==0
            elif op in MASK:
                assert len(args)==2; arg=(num(args[0])<<8)|num(args[1])
            elif op in REG:
                assert len(args)==1; a=reg(args[0])
            elif op in REGIMM:
                assert len(args)==2; a=reg(args[0]); arg=num(args[1],7 if op in {'SHL','SHR'} else 255)
                if op=='WRITE': arg <<= 8
            elif op in REGREG:
                assert len(args)==2; a=reg(args[0]); arg=reg(args[1])
            elif op=='WAIT':
                assert len(args)==1; arg=num(args[0],65535)
            elif op in BRANCH:
                assert len(args)==(1 if op in ('JMP','CALL') else 2)
                if op not in ('JMP','CALL'): a=reg(args[0])
                arg=num(args[-1],len(lines)-1)
            else: raise ValueError(f'unknown opcode {op}')
            words.append((OPS[op]<<19)|(a<<16)|arg)
        except (AssertionError, ValueError, KeyError) as e:
            raise ValueError(f'line {n}: invalid {op} operands {args}: {e}') from e
    return words

def nibbles(words):
    return [(w>>shift)&15 for w in words for shift in range(0,24,4)]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('-o','--output',type=Path)
    p.add_argument('--format',choices=['hex','nibbles'],default='hex')
    a=p.parse_args()
    words=assemble(a.source.read_text())
    out='\n'.join(f'{w:06x}' for w in words)+'\n' if a.format=='hex' else ' '.join(f'{n:x}' for n in nibbles(words))+'\n'
    if a.output: a.output.write_text(out)
    else: print(out,end='')
if __name__=='__main__': main()
