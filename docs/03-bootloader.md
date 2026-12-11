# HC-LINK V5 — bootloader (`LINK_IAP V2.00`) and firmware update

Tags: **[obs]** observed · **[inf]** inferred · **[?]** unknown.

## 1. Flash layout **[obs]**

| Range | Content |
|---|---|
| 0x08000000–0x08003BFF | bootloader `LINK_IAP V2.00` (version string at 0x08003A3A) |
| 0x08005000–0x0802C12B | application `LINK V1.0.0.14` = HC-Programmer `Firmware/LINK.bin` (160 044 bytes); vector table at 0x08005000 (SP 0x20009310, reset 0x08005369) |
| 0x08026750 | **update marker** word inside the application image (`FF FF FF FF` in LINK.bin) |
| 0x08020000 | application version string |

Option bytes: RDP off (`a5 5a`), no write protection. The application's initialised RAM (0xABC bytes) is
stored ARM-RW-compressed at 0x0802BF00 (scatter entry 0x0802BEE0, decompressor 0x0800516C).

## 2. Entering the bootloader **[obs]**

- Host sends ASCII `Update` to the application. It replies `03`, unlocks the internal flash and programs zeros
  into the marker word at 0x08026750 (FUN_0800a9f8(2, 0x08026750, 0, 0)), then resets.
- The other reboot commands (driver 0/1/3/5/6 `35`, driver 2/4 `E8`) do **not** touch the marker: they restart the
  application ([50-common.md](50-common.md) §4).
- The bootloader stays in update mode while the marker is not valid **[inf]** (the bootloader holds the literal
  0x08026750 at 0x08000490).

## 3. Protocol **[obs]**

Same VID:PID 0d29:0204, product "HOLYCHIP BOOTLOADER UPDATE", 64-byte reports, **big-endian** 32-bit addresses:

| Cmd | Request | Reply |
|---|---|---|
| 0x00 | `00` — unlock flash | [0] = status |
| 0x01 | `01` — lock flash | |
| 0x02 | `02 AA AA AA AA` — erase the page at A | |
| 0x03 | `03 AA AA AA AA` + 32 data bytes — program 32 bytes | |
| 0x04 | `04 AA AA AA AA` — read 32 bytes | [0..31] data |
| 0x05 | `05` — version | `LINK_IAP V2.00` |
| 0x06 | `06` — write `0x00FF` to the marker at 0x08026750 (app valid again), then system reset | none |

Command 0x06 is implemented at 0x0800044A: FUN_08000714(2, 0x08026750, 0xFF, 0) then AIRCR reset with
FAULTMASK set **[obs]**.

Update flow used by HC-Programmer **[obs]** (captures): `Update` → wait for the bootloader → unlock → for each
page: erase, program in 32-byte steps → verify by reading back → `06`. Under Wine each OUT/IN round trip took
~1.7 ms and HC-Programmer timed out near 0x08022A00; finishing natively works
(`tools/hclink_boot.py verify|finish|reset`).

## 4. Restoring / replacing firmware without the bootloader

P1 is the MCU's SWD and RDP is off: back up / restore the whole 256 KB with any SWD probe. A reference backup
of a stock unit (bootloader + LINK V1.0.0.14 with the marker bytes `FF 00 00 00`): `re/hclink_stock_flash_256k.bin`
(local only, vendor firmware).
