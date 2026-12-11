# HC-LINK V5 — driver 4: HC32W (RISC-V) via the target's UART ISP

Tags: **[obs]** firmware code/data or host code · **[inf]** inferred · **[?]** unknown.
Host side: [10-host-protocol.md](10-host-protocol.md) §7. NOR store / button: [50-common.md](50-common.md).

## 1. Selection and evidence

- `Choice` + `04`; HC-Programmer uses it for its RISC-V series (HC32W58xx/68xx, `DEV/RSICV/*.ini`) **[obs]**
  (host 0x48ce20).
- Handler `FUN_0801a550`, called as `slot3(p[1], p)`, **switches on p[0]** **[obs]**.
- Family evidence **[inf, strong]**: the standalone flow reads/writes the 8 bytes at **0x1F803F10** (OTP window
  0x1F800000–0x1F803FFF; ini `CP_ID_ADDR` = 0x1F803F24), loads RAM applets to **0x20000000** (cf.
  `RSICV/Burnfiles/*_0x20000000.bin`) and uses 32-bit addresses. Physical link = P2 **TX/RX** = USART3 PB10 (TX) /
  PB11 (RX), the manual's "ISP Program Pins: VDD, GND, TX, RX" **[obs]**.

## 2. USB command set (`FUN_0801a550`) **[obs]**

A = **big-endian** u32 in p[1..4], n = p[5]. Status replies **`03` OK / `04` error**.

| Cmd | Request | Action | Reply |
|---|---|---|---|
| `10` | `10 b0 b1 b2 b3` | sync (§3.3) at baud = p[1..4] **little-endian** | `03` / `04` |
| `11` | `11 A n` | ISP erase (cmd 3, payload A, n) | `03` / `04` |
| `12` | `12 A n m d[n]` (data from p[7]) | ISP write n bytes, mode m (cmd 1 with address) | `03` / `04` |
| `13` | `13 A n` | ISP read n bytes (cmd 5) | success: **raw data from r[0]**; failure `04` |
| `14` | `14 A` | ISP run at A (cmd 4) | `03` / `04` |
| `15` | `15 A x x c` | ISP cmd 7 with payload A + u16 = `r[5]<<8 | r[6]` **of the previous reply** (stale IN buffer), sub-field c << 4 | `03` / `04` |
| `31` | `31 b0 b1 b2 b3` | UART bridge on (baud LE; forwarded length p[63]) | `03` |
| `32`, `"2STOP"` | — | bridge off | `03` |
| `70` | `70 v` | VDD: 0 off, 1 3.3 V, 2 5 V, else off | `03` |
| `E4` | — | — | `03` |
| `E8` | — | USB disconnect (PC10 high) + `NVIC_SystemReset` | none |
| `F4` | `F4 A n` | NOR read | raw data from r[0] |
| `F6` | `F6 A n d[n]` (data from p[6]) | NOR write | `03` |
| `FE` | — | **NOR chip erase** (SPI 0x60), then `04` → NOR 0x7FFFF (power-on driver = 4) | `03` |

HC-Programmer's RISC-V pack uses `FE`, `F6`, `F4`, `E4`, `70`, `31`/`32` **[obs]** (host): i.e. it downloads offline
images to the NOR and can tunnel the target UART through the bridge (or use a PC serial port, "SingleLine",
`CnComm`). A host use of `10`–`15` was not found **[inf]**.

## 3. ISP over the target UART

### 3.1 Frame host → target **[obs]** (`FUN_0800a0d0`, `FUN_080262f2`, `FUN_08026b24`, `FUN_080203f4`)

USART3, **8N1**, baud from the command (standalone: 115200).

| Offset | Size | Content |
|---|---|---|
| 0 | 4 | magic 0xA1B2C3D4, LE on the wire: `D4 C3 B2 A1` |
| 4 | 1 | `EE` |
| 5 | 1 | command: 0 sync, 1 write, 3 erase, 4 run, 5 read, 7 check **[inf names]** |
| 6 | 2 | sub-field (LE): read 0x0010; write `(addr_present << 10) | (mode << 8)`; cmd 7 `count << 4`; else 0 |
| 8 | 2 | L = payload length + 4 |
| 10 | 2 | header sum: u16 byte sum of offsets 0–9 |
| 12 | 4 | payload sum: u32 byte sum. Cmds 3, 4, 5 sum L−4 bytes; **cmds 1 and 7 sum L bytes**, i.e. 4 bytes past the payload (firmware quirk — an emulator talking to real chips must reproduce it, a chip clone must accept it) |
| 16 | L−4 | payload (LE fields) |

12 + L bytes are sent (sync sends only the first 12). Payloads: erase `addr32, n32`; run `addr32`; read
`addr32, (n >> 2) as u16`; write `[addr32 if bit 10] data`; check (7) `addr32, u16`.

### 3.2 Reply **[obs]**
Wait ≤ 100 ticks (≈ 1 s) for 12 bytes (read: 16 + n), accept if **rx[0] == 0xD4 and rx[5] == 0**. Read data starts
at rx[16]. RX is interrupt-driven (IRQ39 0x08022790, ring at 0x20002F70).

### 3.3 Sync (`FUN_0800cb94(baud)`) **[obs]**
USART3 at baud, RX interrupt on, PC9 = 1 / PC8 input; up to **5 tries** of: VDD off, VDD 3.3 V, 100 ms, send the
12-byte sync header, wait 1 s. The chip's ROM loader therefore answers on its UART shortly after power-up **[inf]**.

### 3.4 Writes **[obs]** (`FUN_08025fd0`)
Header plus address in one burst, then the data in 32-byte UART writes; the address is sent only with the first chunk
of each 1 KB block (bit 10). Mode 0 = target RAM; the header byte at 0x200045E3 for flash; 2 for the 0x1F803F10 OTP
words **[obs]**, semantics **[?]**.

### 3.5 Applet protocol **[obs]** (`FUN_0801a404`, after `run 0x20000000`)
Host → target: `55 AA 0B 23 10 mode a0 a1 a2 a3 s0 s1 s2 s3 x` (address and size LE, x = XOR of bytes 2–13).
Target → host within 500 ticks: `55 AA len A3 10 status … x`. For len 0x12: status r[5] = 0 and the u16 at r[19..20]
= the expected checksum.

## 4. Standalone flow (slot 2 `FUN_0801a83c`, button) **[obs]** structure

Slot 1 (0x0801a29c) reads the 1 KB header at NOR 0x000 at power-on. Per press: LED off, run counter++, sync at
115200; read 32 bytes at a header address until byte 0 matches (chip check, 5 tries); optionally program + verify one
block; if the 8 bytes at 0x1F803F10 are blank (FF): write a serial number from 0x200007D4 and verify; optional erase;
program the image from **NOR 0x30000** in 1 KB chunks (each chunk's CRC-16 checked first against a table at
0x20003DCC); load applets from **NOR 0x28000** and **0x2C000** to 0x20000000, run them, check the checksum through the
applet; advance the serial number. Errors → red LED, return codes 1–7 **[obs]** (meanings **[?]**).

## 5. Recipes
- **Emulating driver 4:** implement `FE`/`F6`/`F4`/`E4`/`70`/`31`/`32` (what HC-Programmer uses) with `03` replies
  and raw-data reads; forward bridge traffic to a UART on P2 TX/RX.
- **Programming HC32W directly:** any 3.3 V UART: power-cycle the chip, send the sync header (§3.3) until it answers
  `D4 …` with rx[5] = 0, then erase (3), write (1, 1 KB blocks with address flag), read (5) to verify, using the
  checksum rules of §3.1. RAM applets from `DEV/RSICV/Burnfiles` provide checksum and RF tests **[inf]**.

## Evidence
- `FUN_0801a550` p[0] switch; A big-endian (`p[1]<<24 | …`), `10` baud little-endian.
- `E8`: `bl 0x8029440(0)` (USB off), FAULTMASK, AIRCR at 0x0801a7d8–0x0801a7f6.
- Slot 4 of driver 4 (0x0801a27c) = `FUN_08010f10(2)` (green LED), unlike the other drivers' empty slot 4.
