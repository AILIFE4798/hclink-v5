#!/usr/bin/env python3
"""Recursive callee tree. usage: calltree.py <dis> <index.json> <hexaddr> [depth]"""
import sys, re, json, bisect
dis, idx, root, *rest = sys.argv[1:]
depth = int(rest[0]) if rest else 4
d = json.load(open(idx))
funcs = []; names = {}
for f in d["functions"]:
    e = int(f["address"], 16); names[e] = f["name"]
    for r in (f.get("body") or {}).get("ranges", []):
        funcs.append((int(r["start"], 16), int(r["end"], 16), e))
funcs.sort(); starts = [f[0] for f in funcs]
def owner(a):
    i = bisect.bisect_right(starts, a) - 1
    if i >= 0 and funcs[i][0] <= a <= funcs[i][1]: return funcs[i][2]
    return None
pat = re.compile(r"^\s*([0-9a-f]+):\s+(?:[0-9a-f]{4} ?[0-9a-f]{0,4})\s+(bl|blx|b\.w)\s+0x([0-9a-f]+)")
callees = {}
for line in open(dis):
    m = pat.match(line)
    if m:
        s, dst = int(m.group(1), 16), int(m.group(3), 16)
        o = owner(s)
        if o is None or owner(dst) == o: continue
        callees.setdefault(o, [])
        if dst not in callees[o]: callees[o].append(dst)
skip = {int(x, 16) for x in "8016104 8017104 8008a98 8008a54 801a19c 801a1b0 80056ac 80057f6 80253a0 8025280 800ab94".split()}
seen = set()
def rec(a, lv):
    tag = " *" if a in skip else ""
    print("  " * lv + f"0x{a:08x} {names.get(a,'')}{tag}" + (" (seen)" if a in seen and callees.get(a) else ""))
    if a in seen or a in skip or lv >= depth: return
    seen.add(a)
    for c in callees.get(a, []): rec(c, lv + 1)
rec(int(root, 16), 0)
