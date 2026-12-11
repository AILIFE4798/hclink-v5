#!/usr/bin/env python3
"""For each line of an objdump -M intel listing that references a .rdata VA holding a UTF-16 string,
append the string. usage: wsref.py <pe> <listing> [start_va stop_va]"""
import importlib.util, os, re, sys
spec = importlib.util.spec_from_file_location("vt", os.path.join(os.path.dirname(__file__), "vtables.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
pe = m.PE(sys.argv[1])
lo = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0
hi = int(sys.argv[4], 16) if len(sys.argv) > 4 else 1 << 32


def ws(va):
    o = pe.off(va)
    if o is None:
        return None
    s = ""
    for i in range(120):
        c = pe.d[o] | pe.d[o + 1] << 8
        if c == 0:
            break
        if c < 9 or (13 < c < 32) or 0xd800 <= c < 0xe000:
            return None
        s += chr(c); o += 2
    return s if len(s) >= 2 else None


for l in open(sys.argv[2]):
    mm = re.match(r"\s*([0-9a-f]+):", l)
    if not mm:
        continue
    a = int(mm.group(1), 16)
    if not lo <= a < hi:
        continue
    l = l.rstrip("\n")
    for h in re.findall(r"0x(6[5-9a-c][0-9a-f]{4})\b", l):
        s = ws(int(h, 16))
        if s:
            l += "   ; L\"%s\"" % s
    print(l)
