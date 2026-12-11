#!/usr/bin/env python3
"""List / dump callees of decompiled functions (re/link_app_pseudo/functions).
usage: callees.py [-d depth] [-x addr,addr] [--dump] root [root...]"""
import re, sys, os, argparse
D = os.path.join(os.path.dirname(__file__), '../../re/link_app_pseudo/functions')
def body(a):
    p = os.path.join(D, '0x%x.c' % a)
    if not os.path.exists(p): return None
    t = open(p).read()
    i = t.find('// pseudocode:')
    return t[t.find('\n', i)+1:] if i >= 0 else t
ap = argparse.ArgumentParser(); ap.add_argument('-d', type=int, default=1)
ap.add_argument('-x', default=''); ap.add_argument('--dump', action='store_true'); ap.add_argument('roots', nargs='+')
a = ap.parse_args()
excl = {int(x, 16) for x in a.x.split(',') if x}
seen = []; q = [(int(r, 16), 0) for r in a.roots]; s = set()
while q:
    f, dep = q.pop(0)
    if f in s or f in excl: continue
    s.add(f); b = body(f); seen.append((f, dep, b))
    if b and dep < a.d:
        for m in re.findall(r'FUN_([0-9a-f]{8})', b):
            q.append((int(m, 16), dep+1))
for f, dep, b in seen:
    n = len(b.splitlines()) if b else 0
    print('%s%08x  (%d lines)' % ('  '*dep, f, n))
    if a.dump and b and dep > 0 or (a.dump and b and len(a.roots)>0 and dep==0 and a.d==0):
        print(b)
