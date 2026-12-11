# HC-LINK V5 — common firmware infrastructure

Tags: **[obs]** firmware code/data or RAM dump · **[inf]** inferred · **[?]** unknown.
USB transport, ASCII commands and the driver table pointers: [02-usb-transport.md](02-usb-transport.md).
Pins: [01-hardware.md](01-hardware.md). Family chapters: [20](20-flash-hc89.md), [21](21-arm-hc32.md),
[30](30-otp-mtp.md), [40](40-riscv-hc32w.md).

## 1. Driver tables

`Choice n` stores a pointer (RAM 0x20000044) to one of seven 20-byte tables of five function pointers
([02-usb-transport.md](02-usb-transport.md) §2.2). `Choice` only changes the pointer; it does **not** call slot 1
**[obs]**.

| Slot | Offset | Caller | Behaviour |
|---|---|---|---|
| 0 | +0x00 | none found | `return 0` in all drivers |
| 1 | +0x04 | `main` once at power-on (0x08027180), for the driver whose index is in **NOR byte 0x7FFFF** (0x080270d6 → `FUN_08007200`) | init: load the offline-image header, set the LED |
| 2 | +0x08 | `main` loop, every pass after the button is sampled (0x08027188) | standalone programming when the button flag 0x200007BB (or a host `42`) is set |
| 3 | +0x0C | `FUN_080234e0`, every online report: `slot3(p[1], 0x200053CC)` | command handler |
| 4 | +0x10 | none found | `bx lr`; driver 4: `FUN_08010f10(2)` (green LED) |

| Drv | Family | Slot 1 (init) | Slot 2 (standalone) | Slot 3 (handler) | Dispatch on |
|---|---|---|---|---|---|
| 0 | FLASH HC88/HC89 | `FUN_0801b718` (NOR 0x18000) | `FUN_08012558` + `FUN_08012ac8` | `FUN_08020e24` | p[0] |
| 1 | OTP | `FUN_08018e0c` | `FUN_08013940` | `FUN_08019d40` | p[0] |
| 2 | ARM HC32 | `FUN_08005e68` (NOR 0x0000) | 0x08005d28 | `FUN_08006050` | **p[1]** |
| 3 | MTP | `FUN_08012260` | `FUN_08016818` | `FUN_0801741c` | p[0] |
| 4 | RISC-V HC32W | 0x0801a29c (NOR 0x0000, 1 KB) | `FUN_0801a83c` | `FUN_0801a550` | p[0] |
| 5 | MTP (HC18M003A type) | 0x08015dd8 (→ `FUN_08012260`) | `FUN_08014584` | `FUN_08015548` | p[0] |
| 6 | OTP (HC18P123B1 type) | 0x08009926 (→ `FUN_08018e0c`, `FUN_08006868`) | `FUN_08008d04` | `FUN_08009290` | p[0] |

## 2. Main loop and power-on **[obs]**

1. PC10 high (USB D+ pull-up off), clocks, peripherals; TIM4 10 ms tick (PSC 719, ARR 1000, IRQ30 increments
   0x200006FA).
2. 5 ms; red/green LEDs alternate 3 × (50 ms + 50 ms).
3. Read NOR 0x7FFFF → select that driver (`FUN_08007200`, values 0–6, others → 0); read 512 bytes at NOR 0x1000 into
   0x200051CC (use **[?]**); call slot 1 → **green = valid offline image, red = none / invalid**.
4. USB on (PC10 low). Loop: sample the button (`FUN_080070f8`), call slot 2; USB reports arrive by interrupt and are
   handled by `FUN_080234e0` (ASCII commands, CMSIS-DAP or slot 3).

## 3. LEDs and button **[obs]**

- `FUN_08010f10(n)`: PA9 and PA10 first both inputs (off); n = 1 → PA10 output low (**red**), 2 → PA9 (**green**),
  3 → both, 0 → off. Every call also writes GPIOB BRR = 0x200 (PB9 low), a side effect on the 5 V-mode VDD pin.
- Standalone runs: LED off while running, red on error **[obs]**, green on success **[inf]**.
- Host LED control: driver 0 `70` (bit 3: 1 = green), drivers 1/3/5/6 `70` (bit 3: 1 = **red**), driver 2 `F9`
  (p[3] = 1 green) and status replies (`$` green, `B` red).
- **Button PA0**, active low, 10 ms debounce (`FUN_08010dec`), sampled every main-loop pass into 0x200007BB. The
  vendor manual says holding it while plugging in keeps the device in the bootloader **[?]** (bootloader code not
  checked). No buzzer code in the application **[obs]**.

## 4. Reboot behaviour **[obs]**

No watchdog is used by the application. Every reboot is `NVIC_SystemReset` (FAULTMASK, DSB, AIRCR =
`(AIRCR & 0x700) | 0x05FA0004`, DSB, loop); Ghidra drops the AIRCR store.

| Trigger | Before the reset | Result |
|---|---|---|
| ASCII `Update` | reply `03`, zero the update marker at 0x08026750, 200 ms | bootloader stays in update mode ([03-bootloader.md](03-bootloader.md)) |
| driver 0 `35`, driver 4 `E8` | **USB disconnect**: `FUN_08029440(0)` → `FUN_08022cc4(0)`: USB CNTR = FRES|PDWN, PC10 high | application restarts |
| drivers 1/3/5/6 `35` | 200 ms | application restarts |
| driver 2 `E8` | nothing | application restarts |

Paths without the explicit disconnect still drop off the bus: the reset stops the USB peripheral and `main` holds
PC10 high until it re-enables USB **[inf]**.

## 5. Offline (standalone) programming and the NOR store

### 5.1 Hardware and primitives **[obs]**
MX25L-type SPI NOR on SPI1 (PB3 SCK, PB4 MISO, PB5 MOSI, remapped), CS = PA15; 512 KB (marker at 0x7FFFF)
**[inf]**. `FUN_0801bce8(buf, addr, n)` = READ (`03` + 24-bit address); `FUN_0801bfa0(buf, addr, n)` = page program
(WREN, `02`, status wait) in 256-byte pieces; `FUN_0801bd34` = chip erase (`60`); `FUN_08009d34(n)` 4 KB sector erase
at (n−1)·0x1000, `FUN_08009d16(n)` 32 KB block at (n−1)·0x8000 (`52`), `FUN_08009cf8(n)` 64 KB block at
(n−1)·0x10000 (`D8`).

### 5.2 Flow
1. Host selects the family's driver (`Choice`), writes the image with the driver's NOR commands (the first write or
   erase also writes the driver index to **NOR 0x7FFFF**), reads it back, then usually reboots the HC-LINK (`35` /
   `E8`).
2. At power-on, slot 1 of the driver named by 0x7FFFF loads the image header; LED green = valid.
3. Button (PA0) or host `42` → slot 2 runs one programming cycle and reports the result (LED; drivers 1/3/5/6 also send
   a USB report `00 …` / `01 code` if connected).

| Driver | NOR write / read / erase commands | Index written to 0x7FFFF |
|---|---|---|
| 0 | `12 a0 a1 a2 n d…` (first write at 0x018000 erases 64 KB blocks 0x10000/0x20000/0x30000/0x70000) / `13` | `00` |
| 1 | `12` (erase list in [30-otp-mtp.md](30-otp-mtp.md) §4) / `13` | `01` |
| 2 | `F6 … 01` + 16 data reports per KB / `F4` / `FE` chip erase | `02` |
| 3, 5, 6 | `12` / `13` | `03` / `05` / `06` |
| 4 | `F6 A n d…` / `F4` / `FE` chip erase | `04` |

### 5.3 NOR map (all drivers share the chip; one image at a time) **[obs]**

| NOR | Driver 0 | Driver 2 | Drivers 1/3/5/6 | Driver 4 |
|---|---|---|---|---|
| 0x00000 | — | header (0xC00 bytes) | header, config image, calibration data ([30-otp-mtp.md](30-otp-mtp.md) §4) | 1 KB header |
| 0x01000 | 512 bytes read by `main` at boot **[?]** | | | |
| 0x01E00 | | config block (CRC) | | |
| 0x02000 | | image data | | |
| 0x05000–0x05FFF | | | CIF (parameter block + calibration programs), key seed, EEPROM | |
| 0x08000–0x0FFFC | | append-only 4-byte record logs (two halves 0x8000/0xC000) | | |
| 0x10000 | | 9-byte serial records to 0x17FF0 | code (0x400 bytes per 0x200 words) | |
| 0x18000 | **0x200-byte parameter block** (byte 0x1BE = clock delay) | | | |
| 0x1A000 / 0x1C000 / 0x1E000 | data / boot / option segment | | | |
| 0x20000 (0x30000) | code | | | |
| 0x28000, 0x2C000 | | | | RAM applets |
| 0x30000 | | | | code image |
| 0x7FFFF | power-on driver index | ← | ← | ← |

### 5.4 Driver-2 (ARM) image header **[obs]** (`FUN_08005e68`, first 0xC00 bytes loaded to 0x200045CC)

| Offset | Content |
|---|---|
| 0x13–0x16 | image size, u32 **big-endian** (clamped to 0x40000) → 0x200009DC |
| 0x18 | flash-algorithm family (as `EB` p[3]) |
| 0x1E | VDD mode (as `EC`) |
| 0x26 | the host sends its config byte 0x26 with `E7` after a connect **[obs]** host; same block as this header **[inf]** |
| 0x27–0x28 | u16 LE → 0x200009F0; treated as 0 in the header CRC |
| 0x35 | flags; bit 2 enables the 9-byte serial-record region (0x10000–0x17FF0) |
| 0x3D–0x44 | 8 bytes → 0x200007D4 (serial seed **[?]**) |
| 0x45–0x46 | u16 LE → 0x200009F2 |
| 0x47 | → 0x200009EC |
| 0x49–0x4C | u32 BE → 0x200009F8 |
| 0x60, 0x63 | `EB` p[5] (reset wait − 2 ms), `EB` p[6] |

Checks: CRC over 0x0000–0x0BFF (bytes 0x27–0x28 as 0) is stored at config-block +0x14; the config block 0x1E00–0x1FFF
carries its own CRC at +0x12 (computed with bytes 0x12–0x13 as 0, `FUN_080071cc`). 0x2000 bytes of image data are read
to 0x20003DCC at load, the rest is streamed.

### 5.5 CRC and record logs
- CRC routine `FUN_0800a0a4`; table at 0x0802BB24 starts `0000 1021 2042 3063` = **CRC-16/CCITT, polynomial 0x1021**
  **[obs]**; initial value / reflection **[?]**.
- Record logs 0x8000–0xBFFC and 0xC000–0xFFFC: append-only 4-byte entries, the first erased word marks the end
  (`FUN_08011378`, `FUN_08011068`) → programming counter / count limit **[inf]**.
- 0x10000–0x17FF0: 9-byte records (8 data bytes + checksum) → serial-number log **[inf]**.

## 6. UART bridge (drivers 0, 2, 4) **[obs]**

| | Driver 0 | Driver 2 | Driver 4 |
|---|---|---|---|
| on | `31 b0..b3` (length p[63]) / `33 b0..b3` (whole report) | `xx 31 b0..b3` | `31 b0..b3` |
| off | `32` or `"2STOP"` at p[0..4] | `xx 32` or `"2STOP"` at p[1..5] | `32` or `"2STOP"` |
| reply | `03` | `24` | `03` |

- On: USART3 (PB10 TX / PB11 RX = P2 TX/RX), 8N1, RXNE + IDLE interrupts (`FUN_080291f0`), baud = u32 LE; PC9 = 1 and
  PC8 input (SWDIO line released); flag 0x200006EC = 1 (or 2 for driver-0 `33`).
- USB → UART: every report that is not the stop string: flag 1 → p[63] bytes from p[0] (driver 0 waits 50 µs first,
  `FUN_08020448`; drivers 2/4 `FUN_080203f4`); flag 2 → all 64 bytes.
- UART → USB (IRQ39): bytes collect at 0x20002F70; after 64 bytes or an IDLE interrupt one 64-byte IN report is sent
  (`FUN_080253be`). **No length byte**; the buffer is zeroed after each send, so short reports are zero-padded.
- Off: USART disabled, PC9 = 0, PC8 output.

## 7. Timeouts (summary) **[obs]**

| What | Limit |
|---|---|
| driver 0 connect | `71` p[3] × 10 ms |
| driver 0 STATUS polls | `71` p[5..6] |
| driver 2 algorithm call | 100 DHCSR polls per wait; connect 100 000 polls |
| drivers 1/3/5/6 | busy poll 27000 clocks (drv 3); entry handshakes ≤ 1000 × 1 ms (drv 5/6); program pulse try × (q[2]+1) × 5 µs, ≤ 3 (+3) tries (drv 1) |
| driver 4 | ISP reply 100 ticks (≈ 1 s); sync 5 tries; applet reply 500 ticks |
| host side | per command, 1–10 000 reads × 2000 ms ([10-host-protocol.md](10-host-protocol.md) §2) |

## 8. CMSIS-DAP side (offline mode) **[obs]**

`FUN_08007a70` = DAP_ProcessCommand: handles 0x00–0x06, 0x08–0x0A, 0x10–0x16; other IDs below 0x80 → `FF`. The vendor
range (`FUN_08007b4c`) is **stock DAPLink**: 0x80 unique-ID string, 0x81/0x82 UART line coding get/set, 0x83 UART
read, 0x84 UART write, 0x88 USB test mode, 0x89 reset target if no auto-reset, 0x8A/0x8B/0x8C MSD open/close/write;
0x85–0x87 and 0x8D–0x9F only echo the ID. **There are no Holychip DAP vendor commands.** SWD pins: SWCLK PC5 (TCK),
SWDIO PC8 (TDO), nRESET PB2 (RST); VDD is switched on at `DAP_Connect` ([01-hardware.md](01-hardware.md) §4).

## Evidence
- Reboots: `0x08021c52` (drv 0 `35`), `0x0801a7d8` (drv 4 `E8`) call 0x08029440 → 0x08022cc4; `0x080098a0`,
  `0x08015c8c`, `0x08017b96`, `0x0801a0be` (drv 6/5/3/1 `35`) and `0x080237b6` (`Update`) wait 200 ms; `0x0800645e`
  (drv 2 `E8`) resets directly. All followed by the AIRCR store of 0x05FA0004.
- Slot table values: live RAM dump (`re/hclink_ram.bin`), see [02-usb-transport.md](02-usb-transport.md) §2.2.
