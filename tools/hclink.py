"""HC-LINK V5 (Holychip, 0d29:0204) host client for the documented ASCII commands (docs/hclink-v5.md).
Usage: hclink.py info | online | offline | choice <0-6> | dapinfo
All replies are 64-byte HID IN reports on endpoint 0x81; requests are 64-byte OUT reports (no report ID)."""
import sys, usb.core, usb.util
d = usb.core.find(idVendor=0x0D29, idProduct=0x0204)
if d is None: sys.exit("HC-LINK (0d29:0204) not found")
intf = next(i for i in d.get_active_configuration() if i.bInterfaceClass == 3); n = intf.bInterfaceNumber
if d.is_kernel_driver_active(n): d.detach_kernel_driver(n)
eo = next(e for e in intf if not e.bEndpointAddress & 0x80); ei = next(e for e in intf if e.bEndpointAddress & 0x80)
def q(payload, reply=True):
    eo.write(bytes(payload).ljust(64, b"\0"), 1000)
    return bytes(ei.read(64, 2000)) if reply else None
def text(b): return b.split(b"\0")[0].decode("ascii", "replace")
cmd = sys.argv[1] if len(sys.argv) > 1 else "info"
try:
    if cmd == "info":
        print("GetVersion    ->", text(q(b"GetVersion")))
        print("GetIapVersion ->", text(q(b"GetIapVersion")))
        print("GetUid        ->", q(b"GetUid")[:12].hex())
    elif cmd == "online":  print("OnLine  ->", q(b"OnLine")[:4].hex())
    elif cmd == "offline": print("OffLine ->", q(b"OffLine")[:4].hex())
    elif cmd == "choice":  print("Choice  ->", q(b"Choice" + bytes([int(sys.argv[2])]))[:4].hex())
    elif cmd == "dapinfo":
        for i, nm in ((4, "protocol"), (3, "serial"), (9, "fw ver")):
            r = q([0x00, i]); print(f"DAP_Info {nm:8s}:", r[2:2 + r[1]].rstrip(b"\0").decode("ascii", "replace"))
        r = q([0x00, 0xF0]); print("DAP_Info caps    :", r[2:2 + r[1]].hex())
finally:
    usb.util.release_interface(d, n)
    try: d.attach_kernel_driver(n)
    except Exception: pass
