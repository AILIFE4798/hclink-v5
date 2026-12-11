#!/usr/bin/env python3
"""Dump an HC-LINK usbmon-style JSONL capture as an OUT/IN transcript.

usage: python3 -I capdump.py <capture.jsonl> [--all] [--raw]

Prints `line  t(rel s)  dir  data(trimmed trailing zeros)`; ASCII payloads are shown as text.
Runs of bootloader 0x03/0x04 (program/read) packets are collapsed unless --all.
Line numbers are 1-based line numbers in the JSONL file.
"""
import json
import sys


def trim(h):
    b = bytes.fromhex(h)
    n = len(b)
    while n > 1 and b[n - 1] == 0:
        n -= 1
    return b[:n]


def show(b):
    if len(b) >= 4 and all(32 <= c < 127 for c in b[:4]):
        txt = b.split(b"\0")[0]
        rest = b[len(txt):]
        if all(32 <= c < 127 for c in txt):
            return '"%s"' % txt.decode() + (" +" + rest.hex(" ") if rest.strip(b"\0") else "")
    return b.hex(" ")


def main():
    path = sys.argv[1]
    allp = "--all" in sys.argv
    t0 = None
    events = []
    for ln, line in enumerate(open(path), 1):
        d = json.loads(line)
        if "t" not in d:
            continue
        if t0 is None:
            t0 = d["t"]
        ep = d.get("ep")
        if ep == 1 and d["ev"] == "S" and "data" in d:
            events.append((ln, d["t"] - t0, "OUT", trim(d["data"])))
        elif ep == 129 and d["ev"] == "C":
            if "data" in d:
                events.append((ln, d["t"] - t0, "IN ", trim(d["data"])))
            elif d.get("status") not in (0, None):
                events.append((ln, d["t"] - t0, "IN!", ("status %s" % d["status"]).encode()))
        elif ep in (0, 128) and d["ev"] == "S":
            events.append((ln, d["t"] - t0, "CTL", json.dumps({k: v for k, v in d.items() if k not in ("t", "ev", "xfer", "dev")}).encode()))
    skip = 0
    prev = None
    for i, (ln, t, dr, b) in enumerate(events):
        key = (dr, b[:1]) if dr != "CTL" else None
        if not allp and dr == "OUT" and b[:1] in (b"\x03", b"\x04") and prev == key:
            skip += 1
            prev = key
            continue
        if not allp and dr == "IN " and skip and prev == ("OUT", b[:1]) :
            pass
        if skip and dr == "OUT":
            print("      ... %d similar OUT packets collapsed" % skip)
            skip = 0
        if skip and dr == "IN ":
            continue
        prev = key if dr == "OUT" else prev
        s = b.decode() if dr in ("CTL", "IN!") else show(b)
        print("%6d %10.4f %s %s" % (ln, t, dr, s))
    if skip:
        print("      ... %d similar OUT packets collapsed" % skip)


if __name__ == "__main__":
    main()
