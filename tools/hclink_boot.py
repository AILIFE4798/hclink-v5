#!/usr/bin/env python3
"""HC-LINK V5 bootloader ("HOLYCHIP BOOTLOADER UPDATE", LINK_IAP) over hidraw.
Protocol (recorded from HC-Programmer + bootloader disassembly, 64-byte HID reports, big-endian addr):
  00            flash unlock            -> reply[0] = status
  01            flash lock
  02 AAAAAAAA   erase 1 KB page at A
  03 AAAAAAAA + 32 data   program 32 bytes
  04 AAAAAAAA   read 32 bytes           -> reply[0:32]
  05            version string ("LINK_IAP V2.00")
  06            system reset (no reply)
usage:
  hclink_boot.py verify FILE            read back and compare (read-only), report first unwritten addr
  hclink_boot.py finish FILE            program the unwritten tail (must be erased = FF), verify, lock
  hclink_boot.py reset                  reboot the HC-LINK (only after a complete, verified image)"""
import glob, os, select, sys

BASE = 0x08005000

def find_dev():
    for p in glob.glob("/sys/class/hidraw/hidraw*/device/uevent"):
        u = open(p).read()
        if "HID_ID=0003:00000D29:00000204" in u and "BOOTLOADER" in u:
            return "/dev/" + p.split("/")[4]
    sys.exit("bootloader HID device not found (HID_NAME must contain BOOTLOADER)")

dev = find_dev()
fd = os.open(dev, os.O_RDWR)

def xfer(b, reply=True):
    os.write(fd, bytes(b).ljust(64, b"\0"))
    if not reply:
        return None
    r, _, _ = select.select([fd], [], [], 1.0)
    if not r:
        raise TimeoutError("no reply to %02x" % b[0])
    return os.read(fd, 64)

def a4(a): return a.to_bytes(4, "big")
def read32(a): return xfer([4] + list(a4(a)))[:32]

def image(path):
    d = open(path, "rb").read()
    return d + b"\xff" * (-len(d) % 32)

cmd = sys.argv[1]
print("device", dev, "version", xfer([5]).split(b"\0")[0].decode())
if cmd == "verify" or cmd == "finish":
    img = image(sys.argv[2])
    first_blank, bad = None, []
    for off in range(0, len(img), 32):
        got = read32(BASE + off)
        if got == img[off:off + 32]:
            continue
        if got == b"\xff" * 32:
            if first_blank is None:
                first_blank = off
            continue
        bad.append(off)
    tail_ok = first_blank is not None and all(
        o < first_blank for o in bad)
    print("image %d bytes; mismatching non-blank chunks: %d %s; first blank chunk: %s" % (
        len(img), len(bad), [hex(BASE + o) for o in bad[:8]],
        hex(BASE + first_blank) if first_blank is not None else "none (complete)"))
    if cmd == "finish":
        if bad:
            sys.exit("refusing: written data differs from the image (needs a full erase first)")
        if first_blank is None:
            print("already complete")
        else:
            st = xfer([0])[0]
            print("unlock status", st)
            for off in range(first_blank, len(img), 32):
                chunk = img[off:off + 32]
                if chunk == b"\xff" * 32:
                    continue
                xfer([3] + list(a4(BASE + off)) + list(chunk))
                if read32(BASE + off) != chunk:
                    xfer([1])
                    sys.exit("verify failed at %08x" % (BASE + off))
            xfer([1])
            print("programmed %08x..%08x, locked" % (BASE + first_blank, BASE + len(img)))
        # full re-verify
        n = sum(read32(BASE + o) != img[o:o + 32] for o in range(0, len(img), 32))
        print("final verify: %d mismatching chunks -> %s" % (n, "OK" if n == 0 else "FAILED"))
elif cmd == "reset":
    xfer([6], reply=False)
    print("reset sent")
os.close(fd)
