#!/usr/bin/env python3
"""Disassemble a range of the HC-LINK stock flash dump (Thumb-2) with capstone.

usage: dis.py <start-hex> [<end-hex>|+<len>]   (addresses are absolute, 0x08000000-based)
       dis.py -b <addr> <n>                    hex dump n bytes
"""
import sys, os
import capstone

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, '..', '..', 're', 'hclink_stock_flash_256k.bin')
BASE = 0x08000000

def main():
    data = open(BIN, 'rb').read()
    if sys.argv[1] == '-b':
        a = int(sys.argv[2], 16); n = int(sys.argv[3], 0)
        b = data[a - BASE:a - BASE + n]
        for i in range(0, n, 16):
            print('%08x: %s' % (a + i, b[i:i + 16].hex(' ')))
        return
    start = int(sys.argv[1], 16)
    if len(sys.argv) > 2:
        e = sys.argv[2]
        end = start + int(e[1:], 0) if e.startswith('+') else int(e, 16)
    else:
        end = start + 0x40
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    off = start
    while off < end:
        code = data[off - BASE:end - BASE]
        n = 0
        for ins in md.disasm(code, off):
            print('%08x: %-10s %s %s' % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str))
            n = ins.address + ins.size
        if n == 0 or n < end:
            if n == 0:
                n = off
            print('%08x: .hword %04x' % (n, int.from_bytes(data[n - BASE:n - BASE + 2], 'little')))
            off = n + 2
        else:
            off = n

if __name__ == '__main__':
    main()
