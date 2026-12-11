#!/usr/bin/env python3
"""Callers/callees from the objdump disassembly (bl/b.w targets) mapped to containing function.
usage: callgraph.py <dis> <index.json> callers|callees <hexaddr>..."""
import sys, re, json, bisect
dis, idx, mode, *addrs = sys.argv[1:]
d = json.load(open(idx))
funcs = []   # (start, end, entry, name)
names = {}
for f in d["functions"]:
    e = int(f["address"], 16); names[e] = f["name"]
    for r in (f.get("body") or {}).get("ranges", []):
        funcs.append((int(r["start"], 16), int(r["end"], 16), e, f["name"]))
funcs.sort()
starts = [f[0] for f in funcs]
def owner(a):
    i = bisect.bisect_right(starts, a) - 1
    if i >= 0 and funcs[i][0] <= a <= funcs[i][1]: return (funcs[i][2], funcs[i][3])
    return (0, "?")
edges = []
pat = re.compile(r"^\s*([0-9a-f]+):\s+(?:[0-9a-f]{4} ?[0-9a-f]{0,4})\s+(bl|blx|b\.w|b)\s+0x([0-9a-f]+)")
for line in open(dis):
    m = pat.match(line)
    if m:
        src, op, dst = int(m.group(1), 16), m.group(2), int(m.group(3), 16)
        if op in ("b",) : continue
        edges.append((src, op, dst))
for a in addrs:
    a = int(a, 16)
    print(f"== {mode} of 0x{a:08x}")
    if mode == "callers":
        s = sorted({(owner(src)[0], owner(src)[1]) for src, op, dst in edges if dst == a})
        for f, n in s: print(f"  0x{f:08x} {n}")
    else:
        s = []
        for src, op, dst in edges:
            if owner(src)[0] == a and owner(dst)[0] != a:
                s.append(f"0x{dst:08x} {names.get(dst,'')}")
        seen=[]
        for x in s:
            if x not in seen: seen.append(x)
        print("  " + "\n  ".join(seen))
