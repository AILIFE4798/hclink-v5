#!/usr/bin/env python3
"""For each call to the given targets, print caller function and the nearest preceding r0/r1 immediates.
usage: argscan.py <dis> <index.json> <hextarget>..."""
import sys, re, json, bisect
dis, idx, *tg = sys.argv[1:]
tg = {int(t, 16) for t in tg}
d = json.load(open(idx)); funcs = []
for f in d["functions"]:
    e = int(f["address"], 16)
    for r in (f.get("body") or {}).get("ranges", []):
        funcs.append((int(r["start"], 16), int(r["end"], 16), e))
funcs.sort(); starts = [f[0] for f in funcs]
def owner(a):
    i = bisect.bisect_right(starts, a) - 1
    return funcs[i][2] if i >= 0 and funcs[i][0] <= a <= funcs[i][1] else 0
lines = [l.rstrip() for l in open(dis)]
pat = re.compile(r"^\s*([0-9a-f]+):\s+(?:[0-9a-f]{4} ?[0-9a-f]{0,4})\s+(\S+)\s*(.*)$")
parsed = [pat.match(l) for l in lines]
for i, m in enumerate(parsed):
    if not m or m.group(2) not in ("bl", "b.w"): continue
    mm = re.match(r"0x([0-9a-f]+)", m.group(3))
    if not mm or int(mm.group(1), 16) not in tg: continue
    regs = {}
    for j in range(i - 1, max(i - 8, 0), -1):
        p = parsed[j]
        if not p: continue
        if p.group(2) in ("bl", "b.w", "b.n", "bx", "pop", "ldmia.w"): break
        r = re.match(r"(r[01]), #(\d+)", p.group(3))
        if p.group(2).startswith("mov") and r and r.group(1) not in regs:
            regs[r.group(1)] = hex(int(r.group(2)))
    print(f"{m.group(1)} in 0x{owner(int(m.group(1),16)):08x} -> {mm.group(1)} r0={regs.get('r0','?')} r1={regs.get('r1','?')}")
