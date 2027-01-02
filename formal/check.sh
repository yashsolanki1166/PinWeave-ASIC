#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if yosys -Q -T -p 'help chformal' | grep -q -- '-lower'; then
    sed '/^sat /i chformal -lower' formal/fifo.ys | yosys -s /dev/stdin
else
    yosys -s formal/fifo.ys
fi
