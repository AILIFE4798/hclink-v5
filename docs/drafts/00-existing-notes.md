> Superseded by docs/01-hardware.md … docs/50-common.md; kept as evidence trail.

# Holychip HC-LINK V5 — hardware, firmware and USB protocol

Reverse-engineering notes for the **HC-LINK V5** programmer/debugger made by Shanghai Holychip (芯圣电子),
sold for their HC89 (8051) and other 8-bit MCUs, and usable as a CMSIS-DAP probe for ARM targets.
Nothing about this device's protocol was published as of 2026-12. This document is written so that
nobody has to start from zero again.

Every statement is tagged:
**[obs]** observed on the device or read directly from its firmware/USB traffic ·
**[inf]** inferred from code structure, not yet confirmed by a test · **[?]** unknown.

Device examined: PCB silk `LINK_V5.0.0.0`, date `2024-05-07`, firmware `LINK V1.0.0.14`,
bootloader `LINK_IAP V2.00`, USB serial embeds the STM32 UID `05d7ff31 31574132 43036222`.
Earlier session notes (Wine captures, HC89 two-wire attempts): `~/Documents/mcu/batterytester/docs/hclink/RE-notes.md`.

![front](hclink/board-front.jpg) ![back](hclink/board-back.jpg)

---

## 1. Hardware

| Part | Marking | Role |
|---|---|---|
| MCU | **STM32F103RCT6** (LQFP64) | DBGMCU 0x10036414 (high density), 256 KB flash, 48 KB RAM **[obs]** |
| NOR flash | MXIC MX25L… (SOP8, U2) | offline-programming image store **[inf]** (SPI1, see pins) |
| Level shifter | TI LVC245A (U3, TSSOP20) | target I/O buffer; direction pin(s) from the MCU **[obs]** (PC9 used as direction in the two-wire code) |
| 2 × inductor "K" (L1, L2) + transistors | — | adjustable target VDD and VPP generation **[inf]** (TIM2/TIM3 + ADC1 enabled at idle) |
| 8 MHz crystal (Y1) | — | HSE |
| LEDs | red "FAIL", green "OK" | status |
| Button | tact switch (bottom right) | offline "program" key **[inf]** |
| USB | USB-A plug + USB-C (both on the same bus) | 0d29:0204 |

**Headers**

- **P1** (top edge, 4 holes): `GND VDD SCK SDA` — the STM32's own SWD (SCK = SWCLK, SDA = SWDIO) **[obs]**
  (this is how the flash was read and backed up).
- **P2** (10-pin box header, target side; back-side silk gives the signal names, the pin numbers below
  assume odd pins in the left silk column **[inf]**):

  | | | |
  |---|---|---|
  | 1 TCK | 2 VPP |
  | 3 TMS | 4 TDI |
  | 5 RST | 6 GND |
  | 7 TX  | 8 VDD |
  | 9 TDO | 10 RX |

  For the HC89 two-wire mode: **SCK = TCK**, **SDA = TDO** (Holychip's own wiring sheets) **[obs]**.

**MCU pin usage** — live GPIO register diffs read over P1 SWD while sending one USB command at a time
(`tools/hclink_pinmap.py`, P2 empty, 2026-12-11), plus code:

*Target signals*

| Pin | Function | Evidence |
|---|---|---|
| PC5 | SWCLK / TCK / two-wire SCK | DAP_SWJ_Pins bit 0 toggles it **[obs]**; bit-banged clock in all drivers **[obs]** |
| PC8 | SWDIO / TMS(DAP) / two-wire SDA / TDO, bidirectional | DAP_SWJ_Pins bit 1 **[obs]**; switches out-pp ↔ input pull-up for reads **[obs]** |
| PC9 | LVC245 direction for PC8: **high = target → MCU (read)** | set whenever PC8 is an input **[obs]** |
| PB2 | **nRESET** (push-pull) | DAP_SWJ_Pins bit 7 **[obs]** |
| PB0 / PB1 | TDI / TMS for the JTAG-style routines of the Holychip drivers | JTAG shift code **[obs]**; DAP_SWJ_Pins TDI (bit 2) drives **nothing** in CMSIS-DAP mode **[obs]** |
| PC13 / PC14 | driven high by the driver-3 chip-entry sequence (0x90), back low after reset | **[obs]**; programming clock/data of that protocol family **[inf]** |
| PB10 / PB11 | USART3 TX / RX — target UART bridge (header TX/RX) | AF-pp / input, USART3 clock on **[obs]** |

*Target power (VDD)* — command `70 0n` (driver 3) or `EC n` (driver 2) **[obs]**

| Pin | Off | VDD mode A (`70 01`) | VDD mode B (`70 02`) | Role |
|---|---|---|---|---|
| PC6 | 0 | 1 | 1 | power switch, active high **[inf]** |
| PA1 | 0 | 1 | 1 | power switch, active high **[inf]** |
| PA2 | 1 | 0 | 0 | power switch, active low **[inf]** |
| PB6 | 1 | 0 | 0 | power switch, active low **[inf]** |
| PB12 | input | output low | input | regulator feedback select for mode A **[inf]** |
| PB9 | input | input | output low | regulator feedback select for mode B **[inf]** |
| PC0 | 0 | 0 | 1 | mode-B path select **[inf]** |
| PC1 / PC2 | — | I²C write | — | bit-banged I²C to a digital potentiometer at address 0x2F (write byte 0x5E; MCP4017/18-type, U1 **[inf]**): level 0x7F (mode A), 0x5A (mode B), 0x40 (cmd 0x22 low level) **[obs]** code |
| PC4 (input) | 0 | 1 | 1 | **VDD sense** (also ADC1 IN14) **[obs]** |

Measured on P2 VDD with no load (DM40, settled readings, 2026-12-11) **[obs]**:

| State | P2 VDD |
|---|---|
| off (`70 03`) | 0.001 V |
| mode A (`70 01`) | **3.138 V** |
| mode B (`70 02`) | **5.146 V** |
| driver-3 chip entry (`90`) | 5.146 V (mode B) |

*Programming voltage (VPP)* — on in the driver-3 chip entry (`90`), off with `EF` **[obs]**

| Pin | VPP off | VPP on | Role |
|---|---|---|---|
| PC7 | 0 | 1 | VPP enable **[inf]** |
| PA3 | 1 | 0 | VPP path switch, active low **[inf]** |
| PB7 | 1 | 0 | VPP path switch, active low **[inf]** |
| PB13 / PB14 / PB15 | input | one of them output low (PB14 = default level) | VPP level select (3 levels; second pot value 0x45 / 0x42 / 0x7F) **[obs]** code |
| PA4 (input) | 0 | 1 | **VPP sense** (also ADC1 IN4) **[obs]** |

VPP level = byte 0 of the driver-3 parameter block (command `01 nn …`), applied by the chip entry `90`;
measured on P2 VPP with no load **[obs]**:

| Level (param byte 0) | Feedback pin | Pot value | P2 VPP |
|---|---|---|---|
| 0 / 1 (default) | PB14 | 0x45 | **8.536 V** |
| 2 | PB13 | 0x42 | **8.857 V** |
| 3 | PB15 | 0x7F | **5.458 V** |
| VPP off (`EF`) | — | — | 0.003 V (VPP is not fed from VDD) |

**The target-side I/O level follows the HC-LINK's own VDD supply** (level shifter powered from that rail),
measured on P2 TCK with SWCLK driven by CMSIS-DAP, no load **[obs]**:

| P2 VDD | TCK high | TCK low |
|---|---|---|
| off | ≈ 0 V (no output) | — |
| 3.14 V (mode A) | 2.80 V | 0.11 V |
| 5.15 V (mode B) | 4.78 V | — |

So with VDD off the probe drives nothing (this is why the stock firmware switches VDD on at DAP_Connect), and
5 V mode means 5 V signals. Whether an external target voltage on P2 VDD can power the shifter with the
HC-LINK supply off (VTref-style) is not tested **[?]**.

> **Warning — CMSIS-DAP mode powers the target.** `DAP_Connect` (offline mode) switches target VDD on
> (power mode A) and `DAP_Disconnect` leaves it on **[obs]**. A board with its own supply gets the HC-LINK's
> VDD pushed against it. Disconnect the HC-LINK's VDD pin for self-powered targets.

*HC-LINK internals*

| Pin | Function | Evidence |
|---|---|---|
| PB3 / PB4 / PB5 | SPI1 SCK / MISO / MOSI (AFIO SPI1_REMAP = 1) → MX25L NOR flash | AF-pp at idle, MAPR bit 0 **[obs]**; NOR **[inf]** |
| PA15 | NOR chip select | output toggled in 11 functions **[obs]**, CS role **[inf]** |
| PA13 / PA14 | MCU SWD (header P1) | **[obs]** |
| PA6, PA8, PA9, PC10, PB8 | LEDs, button, buffer enable … | **[?]** not yet mapped |

## 2. Flash layout

| Range | Content |
|---|---|
| 0x08000000–0x08003BFF | bootloader `LINK_IAP V2.00`, USB product "HOLYCHIP BOOTLOADER UPDATE" **[obs]** |
| 0x08005000–0x0802C12B | application `LINK V1.0.0.14` (= HC-Programmer `Firmware/LINK.bin`, 160 044 bytes) **[obs]** |
| 0x08020000 | application version string `LINK V1.0.0.14` **[obs]** |
| 0x08003A3A | bootloader version string `LINK_IAP V2.00` (also returned by `GetIapVersion`) **[obs]** |

Option bytes: RDP off (`a5 5a`), no write protection **[obs]** — the flash can be read and rewritten
over P1 with any SWD probe. Application vector table at 0x08005000 (SP 0x20009310, reset 0x08005369).
Initialised RAM (0xabc bytes at 0x20000000) is stored ARM-RW-compressed at 0x0802BF00 (scatter entry at
0x0802BEE0, decompressor 0x0800516C) **[obs]**, so RAM tables must be read from a running device or emulated.

Full backup of the examined unit (256 KB, read twice, identical):
`backups/hclink_orig_256k.bin` sha256 `bb4e7017…39aa`. It differs from `LINK.bin` only in 3 padding bytes at
0x08026751 (00 vs FF), written by the bootloader's word padding during an update **[obs]**.

## 3. USB

- VID:PID **0d29:0204**, product "ARM DAPLink CMSIS-DAP" (app) / "HOLYCHIP BOOTLOADER UPDATE" (bootloader) **[obs]**.
- One configuration, **one HID interface numbered 3** (the DAPLink composite numbering with the MSC/CDC
  interfaces removed), class 3, endpoints **0x81 IN / 0x01 OUT, interrupt, 64 bytes, interval 1** **[obs]**
  (config descriptor at 0x08029F99: `09022900…0705810340000107050103400001`).
- Reports are **64 bytes, no report ID** **[obs]**. On Linux the hidraw node is root-only by default.
- The application is ARM **DAPLink** (assert path `..\..\..\source\daplink\cmsis-dap\usbd_user_hid.c`) with
  Holychip additions **[obs]**.

## 4. Two modes: offline (CMSIS-DAP) and online (Holychip)

The HID OUT handler (`FUN_080234e0`) first checks for ASCII commands, then routes everything else **[obs]**:

- **Offline (default after reset)**: packets go to DAPLink's `hid_send_packet` path → standard
  **CMSIS-DAP v1** (DAP_Info protocol "1.10", capabilities 0x13 = SWD + JTAG + atomic, empty vendor/product
  strings) **[obs]**. pyOCD/OpenOCD/Keil can use it as a normal CMSIS-DAP probe for ARM targets.
- **Online** (after `OnLine` or `Choice<n>`): each 64-byte packet is copied to RAM 0x200053CC and passed to
  the **selected driver's command handler** (`driver->handler(packet[1], packet)`, function pointer at
  `driver + 0x0C`) **[obs]**.

### 4.1 ASCII commands (both modes)

Sent as the start of a 64-byte OUT report; compared character by character **[obs]**:

| Command | Effect | Reply (IN, 64 bytes) |
|---|---|---|
| `GetVersion` | — | `LINK V1.0.0.14\0` **[obs]** |
| `GetIapVersion` | — | `LINK_IAP V2.00\0` **[obs]** |
| `GetUid` | — | 12 bytes of the STM32 UID (0x1FFFF7E8, memory order) **[obs]** |
| `OnLine` | online mode on | `03` **[obs]** |
| `OffLine` | online mode off (back to CMSIS-DAP) | `03` **[obs]** |
| `Choice` + 1 byte *n* | select protocol driver *n* (0–6, others → 0), online mode on | `03` **[inf]** (code) |
| `Update` | reply `03`, write the update flag, reboot into the bootloader | `03` **[obs]** (earlier session) |

HC-Programmer's session start (earlier capture): `GetVersion` → `Choice…` → `OnLine` → binary commands → `OffLine`.

### 4.2 Protocol drivers (`Choice` 0–6)

`Choice n` sets the global driver pointer (0x20000044) to one of seven 20-byte tables of five functions
in RAM **[obs]** (values read from a running unit):

| n | table | handler (slot 4 → real function) | command bytes handled | Likely target family |
|---|---|---|---|---|
| 0 (default) | 0x20000754 | 0x0800A071 → `FUN_08020e24` | 0x80–0x9D | **[?]** (DAP-vendor-range IDs; possibly ARM/offline programming) |
| 1 | 0x20000740 | 0x080187A5 → `FUN_08019d40` | 0–6 | **[?]** |
| 2 | 0x20000718 | 0x08005E5D → `FUN_08006050` | 0x00, 0xE6–0xFF | **HC89 (8051) two-wire** **[obs]** (earlier analysis, see below) |
| 3 | 0x2000072C | 0x080170BF → `FUN_0801741c` | 0–0x0B, 0x12–0x15, 0x16–0x27, 0x35, 0x42, 0x43, 0x70–0x75, 0x90, 0xEE, 0xEF | 8-bit OTP/MTP MCU, PIC-style serial programming with VPP **[inf]** |
| 4 | 0x20000768 | 0x0801A291 → `FUN_0801a550` | 0x10–0x15, 0x31–0x33, 0x70, 0xE4, 0xE8, 0xF4–0xF6, 0xFE | **[?]** (0x31/0x32 = UART bridge on/off **[inf]**) |
| 5 | 0x2000077C | 0x080150E9 → `FUN_08015548` | same set as 3 | as 3, different low-level routines **[inf]** |
| 6 | 0x20000790 | 0x08009285 → `FUN_08009290` | same set as 3 | as 3, different low-level routines **[inf]** |

Slots: 0 = init, 1 = ?, 2 = ?, 3 = command handler (`+0x0C`), 4 = no-op/return-0 in most drivers **[obs]**.

### 4.3 Online packet format (drivers 3/5/6) **[obs]**

```
byte 0      command
byte 1..3   address, 24-bit little endian (byte1 = low)
byte 4      length / count
byte 5..    data
```
Online mode does not survive between host USB sessions: after the host releases and re-opens the
interface the HC-LINK answers binary packets as CMSIS-DAP again (`FF` = DAP "invalid command") **[obs]**.
Send `OnLine` (and `Choice n`) at the start of every session.

Replies are a 64-byte IN report whose first byte is the status/result (`03` = ok in several paths,
`00`/`01` per command), followed by data.

Commands seen in the driver 3/5/6 handler (meaning from code; **[inf]** unless noted):

| Cmd | Behaviour |
|---|---|
| 0x00 | reset internal state (`FUN_08011c0c`) |
| 0x01 | load a 32-byte parameter block (chip parameters; byte 0x09 = word width, mask `0xFFFF >> (16-width)`) |
| 0x02 | write/program words at address (special addresses 0xEFEF and 0x8EF1–0x8FEF acknowledged only) |
| 0x03 | read words at address (0xEFF0 → reads configuration word 0x2014 or 0x200B depending on width) |
| 0x04 | read config word 0x8005/0x1005 and compare with 0x9555 (16-bit width) / 0x1555 (narrower) → "blank/valid" flag |
| 0x05 | erase / check (`FUN_08011ae0`), result < 4 = ok |
| 0x06 | sub-function by data byte (0x02 = return a 32-bit value) |
| 0x07–0x0B, 0x12–0x15 | further program/verify steps **[?]** |
| 0x16 | read words → reply |
| 0x18 | reconfigure pins (PB10, PA7 as GPIO), run a timed sequence |
| 0x19 | program block (`FUN_0800862c`) with VPP on/off (`FUN_08025c04`) |
| 0x20 | run sequence with address = length |
| 0x22 | target power with level from the 0x01 parameter block |
| 0x26 / 0x27 | read / program single location |
| 0x35 | reboot the HC-LINK (infinite loop after 200 ms → watchdog / no return) |
| 0x42 | reply `00`, set a flag |
| 0x43 | program `n` words at address+1 |
| 0x70 | target power / VPP control: bit 3 → power mode, low 2 bits select 3 supply profiles (`FUN_080253fc`, `FUN_08025480`, `FUN_080256d8`) **[obs]** structure |
| 0x72, 0x74 | reply `03` |
| 0x90 | **chip entry**: power cycle, then clock out entry patterns 0x2AD5 / 0x74A0 with timed gaps; reply `0x22` |
| 0xEE | read configuration word (0x2014 or 0x200B) |
| 0xEF | VPP off, finish |

HC-Programmer's recorded online sequence (earlier capture, HC89 part selected): `30 01` → `03`;
`71 07 00 f4 00 e8 03 00 00 0a 31` (power/timing settings) → `03`; `90 08 68 6a 73 00 …` (connect + read)
→ after 2.5 s `05 01` = connection failed; then `70 03`, `70 04`, `OffLine` **[obs]**.

### 4.4 Driver 2 (HC89 two-wire) — from the earlier session **[obs]**

Commands keyed on byte 0: 0x00 counter++, 0x31/0x32 UART bridge on/off (USART3), 0x70 power, 0xE4/0xEF
reply 0x24, 0xE5 read STM32 UID, 0xE6 key setup (bytes 1–7 − 0x55, 8–15 + 0x56) → UID reply,
0xE7 *n* interface/pin setup, **0xE8 reboot into bootloader**, 0xEA ?, 0xEB a,b,c,d select driver sub-tables,
**0xEC n target power** (0/1/2), 0xED/0xF4/0xF6/0xF7/0xFC/0xFD/0xFE/0xFF HC-LINK NOR-flash (offline image)
read/write/erase. Do not send unknown commands blindly: 0xE8 reboots, 0xEC switches target power,
0xFE/0xFF write the HC-LINK's own storage.

Two-wire wire format (logic captures): SCK ≈ 300 kHz on PC5/TCK, SDA on PC8/TDO changes 0.3–0.9 µs after
SCK falling edges, 84-clock request cycle `0×5 1×2 0×6 1 0` + ~69 released clocks; data LSB first.

## 5. Bootloader (LINK_IAP V2.00) protocol **[obs]**

Entered with the ASCII `Update` command (or driver-2 0xE8). Same VID:PID 0d29:0204, product
"HOLYCHIP BOOTLOADER UPDATE". 64-byte reports, **big-endian** 32-bit addresses:

| Cmd | Request | Reply |
|---|---|---|
| 0x00 | unlock flash | [0] = status |
| 0x01 | lock flash | |
| 0x02 | `02 AA AA AA AA` erase the 1 KB page at A | |
| 0x03 | `03 AA AA AA AA` + 32 data bytes: program | |
| 0x04 | `04 AA AA AA AA` read 32 bytes | [0..31] data |
| 0x05 | version | `LINK_IAP V2.00` |
| 0x06 | system reset | none |

The application lives at 0x08005000. A working Linux implementation (verify / finish an interrupted update /
reset): `~/Documents/mcu/batterytester/tools/hclink_boot.py`. HC-Programmer under Wine is too slow
(~1.7 ms per round trip) and times out near 0x08022A00; finishing natively works.

## 6. Tools

- `tools/hclink.py info | online | offline | choice n | dapinfo` — ASCII commands and the CMSIS-DAP side
- `tools/hclink_pinmap.py <probe> <steps…>` — live pin mapping: GPIO diff over P1 SWD around each USB command
  (pyusb; needs access to the USB device).
- `~/Documents/mcu/batterytester/tools/hclink_boot.py` — bootloader client.
- Backup/restore over P1 SWD with any CMSIS-DAP probe: `tools/dump_range.py`, `tools/f1_flash.py`
  (flash is unprotected).

## 7. Open questions

1. The LED / button / buffer-enable pins; VDD/VPP under load and the VDD level written by command 0x22 (pot 0x40).
2. Target families of drivers 0, 1 and 4; the per-chip parameter block format (driver 3/5/6 cmd 0x01)
   — HC-Programmer's per-chip `DEV/FLASH/*.dll` files are encrypted.
3. NOR-flash offline image format and the button's offline-programming flow.
4. Which header pins carry PC13/PC14 and PB0/PB1 (trace or probe P2 with a meter while toggling).

*Analysis: Ghidra 12.1.4 via REA on `LINK.bin` V1.0.0.14 (ELF wrapper at 0x08005000 with function symbols
added for the driver tables), live SWD reads through P1, USB tests with `tools/hclink.py`, 2026-12-11.*

## 8. Converted firmware (DAP-HC) — 2026-12-11

The examined unit now runs open firmware (dapboot USB-DFU bootloader + dap42 CMSIS-DAP, project
`~/Documents/mcu/daplink`, board `fw/boards/hclink`): USB 1209:da42 "DAP-HC CMSIS-DAP", CMSIS-DAP v1 HID + CDC
serial (USART3), DFU updates over USB. Restore the stock firmware with an SWD probe on P1 and
`backups/hclink_orig_256k.bin`.

Findings while bringing it up **[obs]**:
- **SWDIO is on the P2 pin labelled TDO**, SWCLK on TCK, nRESET on RST. TMS/TDI are not used for SWD.
- Signals exist only while the HC-LINK's own VDD is on (the shifters run from it), so the firmware switches VDD
  itself: power-on default 3.3 V (stored), 5 V or off by DAP vendor command `0x90 <0|1|2>` (+0x80 = save).
  Reply: `90 00 <mode> <VDD sense> <default>`.
- **With RST connected, an STM32 target's software reset (SYSRESETREQ) does not happen**: the buffer drives NRST
  high and the target cannot pull its own NRST low (RCC_CSR stays 0). Without the RST wire it works
  (RCC_CSR = 0x14000000). Use hardware reset when RST is wired.
- The ARM reference delay loop (`while(--count);`) is removed by GCC, so dap42 ignored the SWD clock and ran
  at full bit-bang speed; through these level shifters that gave occasional bit errors (SWD desync,
  "Unexpected ACK"). With a volatile counter: 1000/1000 block transfers clean from 100 kHz to 4 MHz.
- SWDIO direction: switch the buffer first, then the pin; read with pull-up (as the stock firmware does).
- The UART bridge needed the two UART wires swapped compared with the first guess.
