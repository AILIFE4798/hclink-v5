#!/usr/bin/env python3
"""Which roots reach which targets via bl/b.w. usage: reach.py <dis> <index.json> roots=a,b targets=c,d"""
import sys, re, json, bisect
dis, idx, roots, targets = sys.argv[1:5]
roots = [int(x, 16) for x in roots.split("=")[1].split(",")]
targets = [int(x, 16) for x in targets.split("=")[1].split(",")]
d = json.load(open(idx)); funcs = []; names = {}
for f in d["functions"]:
    e = int(f["address"], 16); names[e] = f["name"]
    for r in (f.get("body") or {}).get("ranges", []):
        funcs.append((int(r["start"], 16), int(r["end"], 16), e))
funcs.sort(); starts = [f[0] for f in funcs]
def owner(a):
    i = bisect.bisect_right(starts, a) - 1
    return funcs[i][2] if i >= 0 and funcs[i][0] <= a <= funcs[i][1] else None
pat = re.compile(r"^\s*([0-9a-f]+):\s+(?:[0-9a-f]{4} ?[0-9a-f]{0,4})\s+(bl|blx|b\.w)\s+0x([0-9a-f]+)")
cal = {}
for line in open(dis):
    m = pat.match(line)
    if m:
        o = owner(int(m.group(1), 16)); dst = int(m.group(3), 16)
        if o is not None and owner(dst) != o: cal.setdefault(o, set()).add(owner(dst) or dst)
for r in roots:
    seen = {r}; st = [r]
    while st:
        x = st.pop()
        for c in cal.get(x, ()):
            if c not in seen: seen.add(c); st.append(c)
    hit = [f"0x{t:08x}" for t in targets if t in seen]
    print(f"{names.get(r, hex(r))}: {' '.join(hit) or '-'}")
