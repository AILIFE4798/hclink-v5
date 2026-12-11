"""Send raw HC-LINK USB commands in order and print the replies. Steps: ascii:<text> (\\xNN escapes) or hex:<bytes>.
The HC-LINK keeps the resulting state (e.g. target power on) after this exits."""
import sys, codecs, usb.core, usb.util
d = usb.core.find(idVendor=0x0D29, idProduct=0x0204)
intf = next(i for i in d.get_active_configuration() if i.bInterfaceClass == 3); n = intf.bInterfaceNumber
if d.is_kernel_driver_active(n): d.detach_kernel_driver(n)
eo = next(e for e in intf if not e.bEndpointAddress & 0x80); ei = next(e for e in intf if e.bEndpointAddress & 0x80)
for st in sys.argv[1:]:
    kind, _, arg = st.partition(":")
    pkt = codecs.escape_decode(arg)[0] if kind == "ascii" else bytes.fromhex(arg)
    eo.write(pkt.ljust(64, b"\0"), 1000)
    try: print(f"{st:20s} -> {bytes(ei.read(64, 3000))[:6].hex()}")
    except usb.core.USBError as e: print(f"{st:20s} -> no reply ({e})")
usb.util.release_interface(d, n)
try: d.attach_kernel_driver(n)
except Exception: pass
