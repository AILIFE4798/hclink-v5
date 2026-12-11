"""Map HC-LINK pins live: snapshot GPIO/AFIO/TIM/ADC registers over the HC-LINK's own SWD (header P1, via a
CMSIS-DAP probe), send one USB command to the HC-LINK, snapshot again, print what changed.

Usage: hclink_pinmap.py <probe-uid> <step> [<step> ...]
  step = ascii:<text>            e.g. ascii:OnLine, ascii:Choice\x02   (\\xNN escapes allowed)
         hex:<bytes>             e.g. hex:7003  (raw 64-byte online packet, zero padded)
         sleep:<ms>
Each step is followed by a snapshot diff. The HC-LINK core keeps running (attach, no halt).
"""
import sys, os, time, logging, codecs
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
logging.basicConfig(level=logging.ERROR)
import wchlink_compat  # noqa
import usb.core, usb.util
from pyocd.core.helpers import ConnectHelper

PORTS = {"A": 0x40010800, "B": 0x40010C00, "C": 0x40011000, "D": 0x40011400}
EXTRA = {"AFIO_MAPR": 0x40010004, "TIM2_CCER": 0x40000020, "TIM2_CCR1": 0x40000034, "TIM2_CCR2": 0x40000038,
         "TIM2_CCR3": 0x4000003C, "TIM2_CCR4": 0x40000040, "TIM2_ARR": 0x4000002C, "TIM3_CCER": 0x40000420,
         "TIM3_CCR1": 0x40000434, "TIM3_CCR2": 0x40000438, "TIM3_CCR3": 0x4000043C, "TIM3_CCR4": 0x40000440,
         "TIM3_ARR": 0x4000042C, "DAC?_none": None}
MODE = {0: "in-analog", 1: "in-float", 2: "in-pull", 3: "in-?"}


def pin_desc(n, odr_bit):
    cnf, mode = n >> 2, n & 3
    if mode == 0:
        m = MODE[cnf]
        return m + ("-up" if odr_bit else "-down") if cnf == 2 else m
    return ["out-pp", "out-od", "AF-pp", "AF-od"][cnf] + "/" + {1: "10M", 2: "2M", 3: "50M"}[mode]


def snapshot(t):
    s = {}
    for p, b in PORTS.items():
        crl, crh, idr, odr = t.read32(b), t.read32(b + 4), t.read32(b + 8), t.read32(b + 12)
        cr = crl | (crh << 32)
        for i in range(16):
            n = (cr >> (4 * i)) & 0xF
            s[f"P{p}{i}"] = (pin_desc(n, (odr >> i) & 1), (odr >> i) & 1, (idr >> i) & 1)
    for k, a in EXTRA.items():
        if a: s[k] = t.read32(a)
    return s


def diff(a, b):
    out = []
    for k in a:
        if a[k] != b[k]:
            if isinstance(a[k], tuple):
                (m0, o0, i0), (m1, o1, i1) = a[k], b[k]
                out.append(f"  {k:6s} {m0:>12s} out={o0} in={i0}  ->  {m1:>12s} out={o1} in={i1}")
            else:
                out.append(f"  {k:10s} {a[k]:#010x} -> {b[k]:#010x}")
    return out or ["  (no change)"]


def usb_dev():
    d = usb.core.find(idVendor=0x0D29, idProduct=0x0204)
    intf = next(i for i in d.get_active_configuration() if i.bInterfaceClass == 3); n = intf.bInterfaceNumber
    if d.is_kernel_driver_active(n): d.detach_kernel_driver(n)
    eo = next(e for e in intf if not e.bEndpointAddress & 0x80); ei = next(e for e in intf if e.bEndpointAddress & 0x80)
    return d, n, eo, ei


def main():
    uid, steps = sys.argv[1], sys.argv[2:]
    d, n, eo, ei = usb_dev()
    try:
        with ConnectHelper.session_with_chosen_probe(unique_id=uid, target_override="cortex_m",
                options={"connect_mode": "attach", "frequency": 1000000, "resume_on_disconnect": True}) as s:
            t = s.target
            prev = snapshot(t)
            for st in steps:
                kind, _, arg = st.partition(":")
                if kind == "sleep":
                    time.sleep(int(arg) / 1000)
                else:
                    pkt = codecs.escape_decode(arg)[0] if kind == "ascii" else bytes.fromhex(arg)
                    eo.write(pkt.ljust(64, b"\0"), 1000)
                    try: rep = bytes(ei.read(64, 1500))[:8].hex()
                    except usb.core.USBError: rep = "(no reply)"
                    time.sleep(0.3)
                    print(f"== {st}  reply {rep}")
                cur = snapshot(t)
                if kind != "sleep":
                    print("\n".join(diff(prev, cur)))
                prev = cur
    finally:
        usb.util.release_interface(d, n)
        try: d.attach_kernel_driver(n)
        except Exception: pass


if __name__ == "__main__":
    main()
