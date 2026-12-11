#!/usr/bin/env python3
"""Print OUT/IN HID packets from a usbmon jsonl capture (trailing zeros trimmed)."""
import json, sys
for fn in sys.argv[1:]:
    print("==", fn)
    t0 = None
    for line in open(fn):
        r = json.loads(line)
        d = r.get("data")
        if not d or r.get("ev") not in ("S", "C"):
            continue
        if r["ev"] == "S" and r["ep"] != 1: continue
        if r["ev"] == "C" and r["ep"] != 129: continue
        t0 = t0 or r["t"]
        b = bytes.fromhex(d).rstrip(b"\0")
        a = b.decode("latin1") if b and all(32 <= c < 127 for c in b[:6]) else ""
        print(f"{r['t']-t0:9.4f} {'OUT' if r['ep']==1 else ' IN'} {b.hex(' ')[:120]} {a[:20]!r}" if a else f"{r['t']-t0:9.4f} {'OUT' if r['ep']==1 else ' IN'} {b.hex(' ')[:120]}")
