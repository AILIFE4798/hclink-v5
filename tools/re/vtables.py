#!/usr/bin/env python3
"""Static helper: find MSVC vtables (via RTTI Complete Object Locator) in a PE32 and print them.

usage: python3 -I vtables.py <pe> [VA-inside-vtable ...]
Without VAs: list every vtable that has RTTI with its class name and slot count.
With VAs: print the vtable(s) containing that VA, slot by slot.
Reads the file only (never executes it).
"""
import struct
import sys


class PE:
    def __init__(self, path):
        self.d = open(path, "rb").read()
        pe = struct.unpack_from("<I", self.d, 0x3C)[0]
        nsec = struct.unpack_from("<H", self.d, pe + 6)[0]
        optsz = struct.unpack_from("<H", self.d, pe + 20)[0]
        self.base = struct.unpack_from("<I", self.d, pe + 24 + 28)[0]
        self.secs = []
        o = pe + 24 + optsz
        for i in range(nsec):
            name = self.d[o:o + 8].rstrip(b"\0").decode()
            vsz, va, rsz, roff = struct.unpack_from("<IIII", self.d, o + 8)
            self.secs.append((name, self.base + va, vsz, roff, rsz))
            o += 40

    def off(self, va):
        for n, sva, vsz, roff, rsz in self.secs:
            if sva <= va < sva + max(vsz, rsz):
                return roff + va - sva
        return None

    def sec(self, va):
        for n, sva, vsz, roff, rsz in self.secs:
            if sva <= va < sva + max(vsz, rsz):
                return n
        return None

    def u32(self, va):
        o = self.off(va)
        return None if o is None else struct.unpack_from("<I", self.d, o)[0]

    def cstr(self, va):
        o = self.off(va)
        e = self.d.index(b"\0", o)
        return self.d[o:e].decode("latin1")


def vtables(pe):
    rdata = [s for s in pe.secs if s[0] == ".rdata"][0]
    _, sva, vsz, roff, rsz = rdata
    res = []
    for a in range(sva, sva + vsz - 8, 4):
        col = pe.u32(a)
        if col is None or pe.sec(col) != ".rdata":
            continue
        sig = pe.u32(col)
        if sig != 0:
            continue
        td = pe.u32(col + 12)
        if td is None or pe.sec(td) != ".data":
            continue
        try:
            name = pe.cstr(td + 8)
        except Exception:
            continue
        if not name.startswith(".?A"):
            continue
        # slots
        slots = []
        v = a + 4
        while True:
            f = pe.u32(v)
            if f is None or pe.sec(f) != ".text":
                break
            slots.append(f)
            v += 4
            if pe.u32(v) is not None and slots and pe.sec(pe.u32(v)) == ".rdata" and pe.u32(pe.u32(v)) == 0 and len(slots) > 0:
                # next COL begins
                pass
        if slots:
            res.append((a + 4, name, slots))
    return res


def main():
    pe = PE(sys.argv[1])
    vts = vtables(pe)
    want = [int(x, 16) for x in sys.argv[2:]]
    for va, name, slots in vts:
        if want and not any(va <= w < va + 4 * len(slots) for w in want):
            continue
        print("vtable 0x%08x %s  (%d slots)" % (va, name, len(slots)))
        if want:
            for i, f in enumerate(slots):
                print("   +0x%03x  0x%08x" % (i * 4, f))


if __name__ == "__main__":
    main()
