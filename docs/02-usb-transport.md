# HC-LINK V5 — USB transport, modes and command dispatch

Tags: **[obs]** observed (device, firmware, capture) · **[inf]** inferred · **[?]** unknown.
Per-family command sets: [20](20-flash-hc89.md), [21](21-arm-hc32.md), [30](30-otp-mtp.md),
[40](40-riscv-hc32w.md); host view: [10-host-protocol.md](10-host-protocol.md).

## 1. Device

| | Application (`LINK V1.0.0.14`) | Bootloader (`LINK_IAP V2.00`) |
|---|---|---|
| VID:PID | 0d29:0204 | 0d29:0204 |
| Product string | `ARM DAPLink CMSIS-DAP` | `HOLYCHIP BOOTLOADER UPDATE` |
| Serial | embeds the STM32 UID (e.g. `0700…05d7ff31 31574132 43036222…`) | — |
| Interfaces | **one HID interface, number 3** | HID ("Custom HID Interface") |

Application configuration descriptor (41 bytes, at 0x08029F99) **[obs]**:
```
09 02 29 00 01 01 00 80 FA      config, 1 interface, bus powered, 500 mA
09 04 03 00 02 03 00 00 06      interface 3, 2 endpoints, HID, iInterface 6
09 21 00 01 00 01 22 21 00      HID 1.00, report descriptor 33 bytes
07 05 81 03 40 00 01            EP 0x81 IN,  interrupt, 64 bytes, 1 ms
07 05 01 03 40 00 01            EP 0x01 OUT, interrupt, 64 bytes, 1 ms
```
Every message is **one 64-byte report without a report ID** in both directions **[obs]**. An emulator must keep
these exact descriptors: HC-Programmer opens the device through hidapi by VID/PID **[inf]**.

The firmware is ARM DAPLink (`source/daplink/cmsis-dap/usbd_user_hid.c`) with Holychip additions **[obs]**.

## 2. Two modes

The HID OUT handler (FUN_080234e0) runs, in this order **[obs]**:

1. **ASCII commands** — compared character by character at the start of the report (table below).
2. If online mode is **off** (default after power-up): the report goes to DAPLink's HID queue → standard
   **CMSIS-DAP v1** (DAP_Info protocol `1.10`, capabilities 0x13 = SWD + JTAG + atomic, empty vendor/product
   strings) **[obs]**. Unknown commands answer `FF` (DAP "invalid").
3. If online mode is **on**: the report is copied to RAM 0x200053CC and handed to the selected
   protocol driver: `driver->handler(report[1], report)` (function pointer at driver + 0x0C) **[obs]**.
   The reply is built at 0x2000540C and sent as one 64-byte IN report.

Online mode does not survive between host USB sessions: after the host closes and re-opens the interface,
binary reports are answered as CMSIS-DAP again **[obs]**. Send `OnLine` / `Choice` at the start of every session.

### 2.1 ASCII commands **[obs]**

| Request (start of the 64-byte OUT report, rest zero) | Effect | Reply |
|---|---|---|
| `GetVersion` | — | `LINK V1.0.0.14\0` |
| `GetIapVersion` | — | `LINK_IAP V2.00\0` (copied from the bootloader at 0x08003A3A) |
| `GetUid` | — | 12 bytes: STM32 UID from 0x1FFFF7E8 in memory order |
| `OnLine` | online on | `03` |
| `OffLine` | online off (back to CMSIS-DAP) | `03` |
| `Choice` + 1 byte *n* | select driver *n* (0–6; others → 0), online on | `03` |
| `Update` | reply `03`, then zero the update marker word at 0x08026750 in the application, reset → bootloader (see 03-bootloader.md) | `03` |

HC-Programmer accepts the device only if `GetVersion` matches a version in its `setting.ini` `LinkVer`
list (`LINK V1.0.0.14,LINK V1.S.0.8`), otherwise it asks to update the firmware **[obs]**.

### 2.2 Protocol drivers

`Choice n` stores a pointer to one of seven 20-byte tables (five functions) in RAM **[obs]**
(values read from a running unit):

| n | table | slot 0 | slot 1 | slot 2 | slot 3 = handler | slot 4 | real handler | commands |
|---|---|---|---|---|---|---|---|---|
| 0 (default) | 0x20000754 | 0x0800A05F | 0x0800A07B | 0x0800A063 | 0x0800A071 | 0x0800A05D | FUN_08020e24 | 0x12/13, 0x30–0x35, 0x5A–0x5F, 0x70–0x76, 0x80–0x9D |
| 1 | 0x20000740 | 0x080130EF | 0x0801882D | 0x080170F9 | 0x080187A5 | 0x080130ED | FUN_08019d40 | 0x01–0x24, 0x35, 0x42, 0x70… |
| 2 | 0x20000718 | 0x08005D23 | 0x08005E69 | 0x08005D29 | 0x08005E5D | 0x08005D21 | FUN_08006050 | 0x00, 0xE4–0xFF |
| 3 | 0x2000072C | 0x080150F3 | 0x080170D3 | 0x080150F7 | 0x080170BF | 0x08013103 | FUN_0801741c | 0x00–0x27, 0x35, 0x42, 0x43, 0x70, 0x90, 0xEE, 0xEF |
| 4 | 0x20000768 | 0x0801A283 | 0x0801A29D | 0x0801A287 | 0x0801A291 | 0x0801A27D | FUN_0801a550 | 0x10–0x15, 0x31, 0x32, 0x70, 0xE4, 0xE8, 0xF4, 0xF6, 0xFE |
| 5 | 0x2000077C | 0x080130F5 | 0x08015DD9 | 0x080130F9 | 0x080150E9 | 0x080130F3 | FUN_08015548 | as 3 |
| 6 | 0x20000790 | 0x080090ED | 0x08009927 | 0x0800927B | 0x08009285 | 0x080090EB | FUN_08009290 | as 3 |

Every handler is called as `slot3(report[1], report)` (0x0802388C `ldrb r0,[r0,#1]`) **[obs]**: driver 2 switches
on that argument (report byte 1); all other drivers ignore it and switch on report byte 0 themselves.

`Choice n` = HC-Programmer's family index from `DEV/Mcu.ini` **[obs]** (host 0x48ce20):

| n | family | dispatch on | chapter |
|---|---|---|---|
| 0 | **FLASH**: HC88 / HC89 (8051), two-wire or JTAG-style (`30 m` selects) | byte 0 | [20-flash-hc89.md](20-flash-hc89.md) |
| 1 | **OTP** (HC15P/HC16P/HC18P/SQ…) | byte 0 | [30-otp-mtp.md](30-otp-mtp.md) |
| 2 | **ARM**: HC32 (SWD + DAPLink flash algorithms) | **byte 1** | [21-arm-hc32.md](21-arm-hc32.md) |
| 3 | **MTP** (HC18M/HC18E) | byte 0 | [30-otp-mtp.md](30-otp-mtp.md) |
| 4 | **RISC-V**: HC32W (UART ISP) | byte 0 | [40-riscv-hc32w.md](40-riscv-hc32w.md) |
| 5 | MTP parts with `.dev [SpecialChips] ishc18m003a = 1` (no VPP) | byte 0 | [30-otp-mtp.md](30-otp-mtp.md) |
| 6 | OTP parts with `.dev [SpecialChips] isHc18p123b1 = 1` | byte 0 | [30-otp-mtp.md](30-otp-mtp.md) |

Driver slots, power-on driver (NOR byte 0x7FFFF) and offline programming: [50-common.md](50-common.md).

### 2.3 Online report layout **[obs]**

Command in byte 0 for drivers 0, 1, 3, 4, 5, 6; the argument layout is per command (family chapters). Common
patterns:
```
NOR access (drivers 0/1/3/5/6 `12`/`13`):  cmd, address 24-bit LE [1..3], length [4], data [5..]
target access (driver 0):                 cmd, address 16-bit LE [1..2] or SFR pairs, length, data
driver 4:                                 cmd, address 32-bit BIG endian [1..4], length [5], data
driver 2:                                 [0] ignored, [1] command, [2] sub-argument, [3..6] 32-bit BIG-endian
                                          address, [7] length/mode, [8..] data
```
Reply: byte 0 = status. Driver 0: `03` ok, `04` failed, `05` connect timeout / ID mismatch, `06` unlock or halt
failed, data from byte 1. Driver 2: `24` (`$`) ok / `42` (`B`) error. Drivers 1/3/5/6: mostly `01` ok, per command.
Driver 4: `03` / `04`. Raw-data reads (NOR, target memory) have no status byte. Unknown commands get no reply in most
drivers.

## 3. Bootloader transport
See `03-bootloader.md`.
