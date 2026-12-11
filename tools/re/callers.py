#!/usr/bin/env python3
"""Reverse call graph from re/hclink_app.dis (bl/b.w targets) mapped to containing function
(function starts from re/link_app_pseudo/decompile-index.json). usage: callers.py [-d depth] addr..."""
import re, sys, json, os, bisect
R = os.path.join(os.path.dirname(__file__), '../../re')
idx = json.load(open(os.path.join(R, 'link_app_pseudo/decompile-index.json')))
starts = sorted(int(f['address'], 16) for f in idx['functions'])
def func_of(a):
    i = bisect.bisect_right(starts, a) - 1
    return starts[i] if i >= 0 else None
calls = {}
for line in open(os.path.join(R, 'hclink_app.dis')):
    m = re.match(r'\s*([0-9a-f]+):\s+[0-9a-f ]+\s+(bl|b\.w)\s+0x([0-9a-f]+)', line)
    if m:
        calls.setdefault(int(m.group(3), 16), set()).add(func_of(int(m.group(1), 16)))
depth = 1; args = sys.argv[1:]
if args[0] == '-d': depth = int(args[1]); args = args[2:]
def show(a, d, seen):
    for c in sorted(x for x in calls.get(a, ()) if x is not None):
        print('  ' * d + '%08x' % c)
        if d < depth and c not in seen:
            seen.add(c); show(c, d + 1, seen)
for a in args:
    print('%08x <-' % int(a, 16)); show(int(a, 16), 1, set())
