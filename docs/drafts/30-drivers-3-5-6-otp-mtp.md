> Superseded by docs/30-otp-mtp.md; kept as evidence trail.

# HC-LINK V5 — drivers 3, 5, 6: Holychip OTP/MTP serial programming (VPP)

Draft, 2026-12-11. Static analysis of firmware `LINK V1.0.0.14` (Ghidra pseudocode in
`re/link_app_pseudo/functions/0x<addr>.c`, disassembly `re/hclink_app.dis`), the live RAM dump `re/hclink_ram.bin`
and the vendor chip files under `re/HC-Programmer/DEV` and `re/HC-Programmer/PIN`. Nothing here was tested on
hardware. Helper scripts written for this analysis: `tools/re/callees.py` (callee tree / dump) and
`tools/re/callers.py` (reverse call graph from the disassembly).

Tags: **[obs]** read directly from code/data · **[inf]** inferred · **[?]** unknown.
All function names are addresses in the application image (base 0x08005000). MCU clock 72 MHz
(`SystemCoreClock` at 0x200000E4 = 0x044AA200 in the RAM dump **[obs]**).

---

## 1. Overview

| | Driver 3 (`Choice\x03`) | Driver 5 (`Choice\x05`) | Driver 6 (`Choice\x06`) |
|---|---|---|---|
| USB handler | `FUN_0801741c` | `FUN_08015548` | `FUN_08009290` |
| Standalone (offline) program routine, driver slot 2 | `FUN_08016818` | `FUN_08014584` | `FUN_08008d04` |
| Wire opcodes | **taken from the 32-byte parameter block** (load address, load data, read, increment, begin/end programming, entry) **[obs]** | **hard-coded** (0x04 load address, 0x06 read, 0x05 increment, 0x14 load data, row/erase sequences 0x07…0x18) **[obs]**; framing (bit counts, parity) from the parameter block | hard-coded, two sets: online 0x02/0x03/0x04/0x05/0x06/0x07, offline/ID 0x03/0x14/0x17/0x18/0x1B/0x1E **[obs]** |
| Word width | 14 or 16 (param byte 9); separate code paths for 16 and "not 16" **[obs]** | 16-bit words, 18-bit frames **[inf]** (from CIF) | 14-bit words + parity at bit 14 (offline routines) **[obs]** |
| Programming voltage | VPP level = param byte 0 **[obs]** | **no VPP in the entry routine** (VDD + key only) **[obs]**; target chips have no VPP pin **[obs]** (HC18M5830A wiring sheet) | VPP level 3 (≈5.5 V) for entry/verify, level 2 (≈8.9 V) for programming (offline) **[obs]** |
| Entry | VPP + VDD, optional cmd `p[0x18]` + 0x2AD5, cmds 0x05/0x0A/0x3A + key (0x74A0 or a scrambled 13-bit seed), cmd 0x0A (16-bit chips); cmd 0x0D (14-bit chips) **[obs]** | VDD, then cmd 0x00 + 16-bit key 0xAC35, cmd 0x01, read must return 0x5555 (≤1000 tries); mode 2: 25-bit 0xFAC35F + 26-bit 0xFFFFFF key **[obs]** | VPP(5.5 V) then VDD, same 0xAC35 / 0x5555 handshake **[obs]**; or VDD-only, key 0xAC35, cmd 0x1E → 0x1555 **[obs]** |
| Programming | per word, **clocked busy-poll** on the data line (≤27000 clocks) **[obs]** | 16-word page latch + row program (HV pulse 1.5 ms), erase 2.5 ms, config 3.5 ms **[obs]** | per word, cmd 0x17 + 100 µs + cmd 0x18 (offline) **[obs]** |
| Chip families (CIF param block → driver) | A, B and C-16 families below **[inf, strong]** | D family (HC18M…F/A/B, HC18E8136/9120/9130) **[inf, strong]** | probably the 14-bit C-family chips (HC18P110/111/113/117/127, SQL581x, SQ111L) **[inf, weak]** |

Evidence for the mapping:
- The RAM dump was taken with driver 3 selected (`*0x20000044 = 0x2000072C`) and the **HC18M121B1** parameter block
  loaded at 0x20008398 (identical to `DEV/MTP/CIF/HC18M121B1.cif` bytes 0–31) **[obs]** → B family uses driver 3.
- Driver 3's 14-bit entry sends wire command **0x0D** literally (`FUN_08017108`) = byte 24 of every A/B-family block;
  its 16-bit entry sends byte 24 (0x18 in the C family) followed by 0x2AD5 **[obs]**.
- Byte 26 (`0x200083B2`) is read only by driver 5 code (`FUN_08015548`, `FUN_08014584`, …) and is non-zero only in
  D-family blocks **[obs]**; D-family `.dev` files put the option words at 0x4000+ (16384…) and driver 5 reads the ID
  at 0x4014/0x4020 and routes writes above 0x2000 to a config-row writer **[obs]**. HC18M5830A (D family) has no VPP
  pin on its wiring sheet, and driver 5's entry never turns VPP on **[obs]**.
- Driver 6's offline routines frame data as 14 bits + even parity at bit 14 and expect 0x1555 / 0x5555
  (= 0x1555 + parity) **[obs]**; only C-family blocks with width 14 set parity mode 2 at bit 14 **[obs]**. Weak.
- Families E/F (shift byte 8 = 1, PIC-style start/stop bit) use a shift that only `FUN_080161c0`, `FUN_0801978c`,
  `FUN_080198fc` honour; the param-driven generic routines `FUN_08019a48`/`FUN_08019b30` that use it belong to
  **driver 1** (`FUN_08019d40`, offline `FUN_08013940`) **[obs]** → E/F are probably driver 1, not 3/5/6 **[inf]**.
- `Choice` is chosen by the PC software; the authoritative chip→driver table is in HC-Programmer.exe, not analysed **[?]**.

**How the PC software most likely programs a chip [inf]:** the online commands give primitives (read, write words,
ID), but IRC/LVD calibration, serial numbers, retries and verify only exist in the standalone routine. Commands
0x12 (write the HC-LINK's NOR flash) + 0x42 (start the standalone routine, same as the button) let the host download
a complete image (code + 0x5000 parameter/CIF area + driver number at NOR 0x7FFFF) and run it; the routine reports
its result over USB (`01 <error>` or `00 [serial bytes]`). The `Choice`/0x01 path is then used for read/verify/ID.

---

## 2. Physical layer

### 2.1 Pins

| Signal | MCU | P2 header (from the existing notes) | Chip pin (wiring sheets) |
|---|---|---|---|
| Clock | **PC5** (GPIOC bit 0x20), push-pull, idles **low** **[obs]** | TCK **[obs, notes]** | PGC **[inf]** |
| Data | **PC8** (GPIOC bit 0x100), push-pull out; input with **pull-down** for reads (CRH nibble 8, ODR bit cleared) **[obs]**; left **low** after every frame **[obs]** | TDO **[obs, notes]** | PGD **[inf]** |
| Buffer direction for PC8 | **PC9**: high = target→MCU while reading, low otherwise **[obs]** | — | — |
| VDD | PC6/PA1/PA2/PB6/PB12/PB9/PC0 + pot 0x2F (see notes) | VDD | VDD |
| VPP | PC7 enable, PA3/PB7 path, PB13/14/15 level, pot2 | VPP | VPP (e.g. HC15P013A0 pin 4 = PB3/VPP) |
| (driver 3 cmd 0x18 only) | PB10 driven low during entry, PA6 set high, PA7 input; PB10 back to floating input afterwards **[obs]** | PB10 = header TX | PCK? **[?]** |
| (calibration) | PC8 becomes an input and a timer counts edges, PA6 high **[obs]** (`FUN_0800c0ec`) | | PGD carries the chip's clock **[inf]** |

The chip wiring sheets (`PIN/*.pdf`) are images; they label chip pins **PGC, PGD, PCK, VPP, VDD, GND** and show a
48-pin ZIF adapter board ("转接板", V2.2) with columns `VDD GND PGC PGD PCK VPP` and jumpers **[obs]**. Which P2 pin
the adapter routes to PCK is not shown **[?]**.

**Correction to the existing notes:** none of the driver 3/5/6 code writes PC13 or PC14; the bit-banged protocol
uses only PC5/PC8/PC9 **[obs]** (PC13 is only read, in `FUN_08025da8`). The "PC13/PC14 high after 0x90" observation
(a real GPIOC change) is explained by the **VPP potentiometer's I²C bus: SDA = PC13 (FUN_08025ddc), SCL = PC14
(FUN_08025d88)**, written by `FUN_08026d50` from `FUN_08025c44`; both lines end high after the stop condition
**[obs]** (coordinator check). They are not target signals.
Also, 0x90 switches **VPP on before VDD** (§2.2), not VDD first.

### 2.2 Power routines and their timing

| Function | Action | Built-in delay |
|---|---|---|
| `FUN_080253fc` | VDD mode A (3.3 V): PB8, PB9 inputs, PB12 out low, PC6=1, pot 0x2F←0x7F, PC0=0, PA2=0, PA1=1, PB6=0 | busy loop ≈0.5 ms **[inf]** |
| `FUN_08025480` | VDD mode B (5 V): PB8, PB12 inputs, PB9 out low, PC6=1, pot←0x5A, PC0=1, PA2=0, PA1=1, PB6=0 | ≈0.5 ms |
| `FUN_080256d8` | VDD off: PC6=0, PC0=0, PA1=0, PA2=1, PB6=1 | **50 ms** |
| `FUN_0802571c(x)` (cmd 0x22) | x≠0 → mode B; x=0 → pot←0x40 with the current feedback pin, PC0=1 … | ≈0.5 ms |
| `FUN_08025c44(level)` | VPP on: PA3=1 (path off), select level pin (1/other→PB14 out low, pot2←0x45; 2→PB13, 0x42; 3→PB15, 0x7F), PC7=1, write pot2, **5 ms**, PB7 output, PA3=0, PB7=0 (path on) | 5 ms before the path opens |
| `FUN_08025c04` | VPP off: PC7=0, PB7 out high, PA3=1 | **10 ms** |
| `FUN_08025e54(order,d1,d2)` | order≠0: VPP on, d2 ms, VDD 5 V, d1 ms; order=0: VDD 5 V, d1 ms, VPP on, d2 ms | |
| `FUN_08025e18(order,d1,d2)` | order≠0: VPP off, d2 ms, VDD off, d1 ms; else reverse | |
| `FUN_080170c8` | `FUN_08025e18(1,5,5)` = VPP off (+10), 5 ms, VDD off (+50), 5 ms ≈ 70 ms | |

Measured levels (existing notes): VDD 3.14 / 5.15 V; VPP level 1 (and 0) 8.54 V, level 2 8.86 V, level 3 5.46 V.

### 2.3 Delay primitives **[obs]**

| Function | Implementation | Unit |
|---|---|---|
| `FUN_08008a54(n)` | SysTick, HCLK/8 = 9 MHz, LOAD = 9000·n | **n ms** |
| `FUN_08008a98(n)` | SysTick, LOAD = 9·n | **n µs** |
| `FUN_08008ad4(n)` | SysTick CLKSOURCE=HCLK, LOAD = 72·n − 55 | n µs (used for the UART-style handshake) |
| `FUN_0800684a(1)` | empty `for` loop, 1 iteration of 8 NOPs | ≈20 cycles ≈ 0.3 µs **[inf]** |

### 2.4 Bit-level frames

All frames are **LSB first**, data changes while the clock is low, the clock pulse is **high then low**, and the data
line is driven low at the end of every frame **[obs]**. Two speeds exist:

- **fast**: half periods = `FUN_0800684a(1)` + call overhead ≈ 0.4–0.6 µs → ≈1 µs per bit, SCK ≈ 0.8–1 MHz **[inf]**
  (cycle estimate, not measured);
- **slow**: half periods = `FUN_08008a98(1)` = 1 µs + overhead → ≈2.5 µs per bit, SCK ≈ 400 kHz **[inf]**.

| Frame | Function | Speed | Bits sent / read |
|---|---|---|---|
| Command | `FUN_08018194(cmd)` (driver 3) | fast | `p[0x0A]` bits of `cmd`; the bit mask wraps after bit 7, so at most 8 meaningful bits **[obs]** |
| Command | `FUN_08019720(cmd)` (drivers 5, 6, some driver-3 paths) | slow | `p[0x0A]` bits, same rule |
| Command | `FUN_08013690(cmd)` (driver 6 offline/ID) | slow | fixed **6** bits |
| Data (driver 3) | `FUN_08018200(v)` | fast | `p[0x0C]` bits of `v | parity16(v) << 16` — even parity of bits 0–15 placed at bit 16, so it is only transmitted when the frame is ≥17 bits **[obs]** |
| Data (generic) | `FUN_0801978c(v)` / `FUN_080161c0(v)` | slow | `p[0x0C]` bits of `(v << p[8])`, plus parity: `p[0x0D]`=0 none, =2 at bit `p[9]`, =1 at bit `p[9]+1`, any other value sends **all zero** (bug) **[obs]** |
| Data (driver 6 offline) | `FUN_080136f0(v)` | slow | fixed 16 bits: `v` (14 bits) with even parity of bits 0–15 forced into **bit 14** **[obs]** |
| Data, 16 bits plain | `FUN_08016088(v)` | slow | 16 bits (used for the key 0xAC35) |
| Data, 25 / 26 bits | `FUN_08016108` / `FUN_08016164` | slow | 25 / 26 bits (driver 5 mode-2 keys) |
| 4 idle clocks | inline after "simple" commands, and after every word in `FUN_08021ca0` | fast | 4 clocks, data low |
| Read (driver 3) | `FUN_080182e8(cmd)` | fast | sends `cmd`, 10 µs, PC9=1, PC8 input pull-down, then **15 clocks if width=14, else `width` clocks**; sample PC8 right after each falling edge; then 2 extra clocks if width=16; PC9=0, PC8 output; result `& (0xFFFF >> (16-width))` **[obs]** |
| Read (generic) | `FUN_08015cd0()` | slow | 16 clocks sampled after the falling edge + 2 extra clocks, no mask **[obs]** |
| Read (driver 6 offline) | `FUN_08013600()` | slow | 16 clocks, no extra clocks, no mask **[obs]** |

Sampling: the clock goes low and PC8 is read a few instructions later, so the target must drive the bit after the
rising edge and hold it past the falling edge **[inf]**. With width 14 the 15th clock's bit is masked off
(stop/parity bit) **[inf]**.

**Busy poll after "begin programming" (driver 3, `FUN_0800862c`, `FUN_080183c8`, `FUN_08018504`) [obs]:** PC9=1,
PC8 input pull-down; then repeat: SCK high, ~0.3 µs, sample PC8, (if high → remember "seen high"; if low and
"seen high" → done), SCK low, ~0.3 µs. One extra clock after done. Timeout after 27000 clocks (≈30 ms **[inf]**) →
failure. The chip is thus **clocked through its programming pulse** and signals completion by a high→low edge on PGD.

---

## 3. The 32-byte parameter block (cmd 0x01 / CIF bytes 0–31)

Cmd 0x01 copies packet bytes 1…32 to 0x20008398 (`p[0..31]`) and sets the read mask 0x2000091A =
`0xFFFF >> (16 − p[9])` **[obs]**. The standalone routine loads the same 32 bytes from NOR 0x5000 instead
(`FUN_08011d00`) **[obs]**. Every `DEV/OTP|MTP/CIF/*.cif` file starts with exactly this block **[obs]** (the RAM dump's
block equals `HC18M121B1.cif` bytes 0–31).

| Off | RAM | Meaning | Used by |
|---|---|---|---|
| 0 | 0x20008398 | **VPP level** 0/1 = 8.5 V (PB14), 2 = 8.9 V (PB13), 3 = 5.5 V (PB15); for cmd 0x22: ≠0 → VDD 5 V | 0x90, `FUN_08025e54`, 0x22 **[obs]** |
| 1 | 0x20008399 | 0/1 **[?]** (driver 1 offline only) | `FUN_08013940` |
| 2 | 0x2000839A | 0x0D / 0x0E / 0x20 **[?]** (driver 1 generic routines) | `FUN_08019a48`, `FUN_08019b30` |
| 3 | 0x2000839B | 0…3 **[?]** (driver 1) | `FUN_08019d40`, `FUN_080140d8` |
| 4–7 | | always 0 in the CIFs | — |
| 8 | 0x200083A0 | **data shift** (start bits before the data) | generic data frame |
| 9 | 0x200083A1 | **word width** (14 or 16) | everywhere |
| 10 | 0x200083A2 | **command bit count** (5, 6 or 8) | command frames |
| 11 | | 0 | — |
| 12 | 0x200083A4 | **data frame bit count** (15, 16 or 18) | data frames |
| 13 | 0x200083A5 | **parity mode** 0 none, 2 at bit `width`, 1 at bit `width+1` | generic data frame |
| 14, 15 | 0x200083A6/A7 | 0x17 / 0x13 in C/D blocks **[?]** (driver 1) | `FUN_080187b0`, `FUN_08019a48` |
| 16 | 0x200083A8 | opcode **load address** | driver 3 |
| 17 | 0x200083A9 | opcode **load data** | driver 3 |
| 18 | 0x200083AA | opcode (= read in A/B) **[?]** | `FUN_08014008` (driver 1) |
| 19 | 0x200083AB | opcode **read data** | driver 3 |
| 20 | 0x200083AC | opcode **[?]** | `FUN_080192c4` (driver 1) |
| 21 | 0x200083AD | opcode **increment address** | driver 3 |
| 22 | 0x200083AE | opcode **begin programming** | driver 3 |
| 23 | 0x200083AF | opcode **end programming** | driver 3 (slot records) |
| 24 | 0x200083B0 | opcode **entry/key** (sent before data 0x2AD5 by 16-bit entries; 0 = skip) | driver 3, 5 (0x90) |
| 25 | 0x200083B1 | opcode **execute instruction / debug** (sent before the calibration programs and by cmd 0x43) **[inf]** | `FUN_08008798`, offline calibration |
| 26 | 0x200083B2 | **driver-5 entry mode** 0/1/2; also selects the ID address (1 → 0x4014, else 0x4020) | driver 5 |
| 27–31 | | 0 | — |

### 3.1 Parameter families found in the vendor CIF files **[obs]**

| Family | Bytes 0–3 | 8–13 (shift, width, cmd bits, –, frame bits, parity) | 16–26 (opcodes: addr data aa read ac inc begin end entry exec mode) | Chips |
|---|---|---|---|---|
| **A** | `01 00/01 0e 01/03` | `00 0e 05 00 0f 00` | `03 04 0b 0b 0b 06 07 08 0d 09 00` | HC15P013A0/A1, HC15P121B1/E2, HC16P012A0, HC18P023B1, HC18P123B1 (all OTP, 14-bit) |
| **B** | `01 01 0d 00` | `00 0e 06 00 0f 00` | `03 04 0c 0c 0c 06 07 08 0d 09 00` | HC18M121B1/E2, HC18M5820/5821, HC18M8110/8111, HC18E121A1 (MTP, 14-bit) |
| **C** | `01/02 00/01 0d 00` | `00 10|0e 08 00 12 02` | `59 5a 1b 56 1b 5c 1d 1e 18 0a 00` (SQ2711L/SQ511B: byte 18 = 0x17) | 16-bit: HC16P100B1/122A1/122B1, HC18P023L/121L/122L/123L/132L-134L/235L, SQ51x, SQL5820/22, HE235L, MTP HC18M002/003/301D-303D/401/5823/5830/5833/602/603/8120/9100; 14-bit: HC18P110A0/B0/L, 111L, 113L, 117L, 120W1, 127L, SQL5810/11, SQ111L, DS5018 |
| **D** | `01 01 0d 00` | `00 10 06 00 12 00` | `59 5a 1b 56 1b 5c 1d 1e 18 0a 00|01|02` | MTP HC18M003A/0341/301F-303F/5830A/5831B/584xA/8130/9120/9130/9229/9230, HC18E8136/9120/9130 |
| **E** | `00 00 20 00` / `00 01 20 00` | `01 0e|10 06 00 10 00` | `09|19 0a|1a 0b|1b … 00 1a|0a 00` | HC18P010A/S, 011S, 110, 110S, 111S, 112S, 113, 114, 120-124, 123S, SQ013S, SQ2711/S |
| **F** | `01|02 00 0e 00` | `01 0e 06 00 10 00` | `09 0a 16 16 16 0c 0d 0e 18 1a 00` | HC16P013/013A0/015A0/015B0, HC18E020L, HC18P010L/013L/015A0/015B0/018A0/020L, SQ013/013L/015L/016L/24041A/501A |

The C-family opcodes truncated to 6 bits (0x59→0x19, 0x5A→0x1A, 0x56→0x16, 0x5C→0x1C) give the E-family set, and
driver 6's offline opcodes 0x1B/0x1D/0x1E/0x18/0x0A coincide with C bytes 18/22/23/24/25 → one opcode space with an
optional 2-bit prefix in 8-bit mode **[inf]**.

### 3.2 CIF file format (2048 bytes) = NOR image 0x5000–0x57FF **[obs]**

`FUN_08011d00` reads NOR 0x5000 (32 B → parameter block), 0x5020 (0x2D0 B), 0x52F0 (0x400 B, discarded), 0x57FC (4 B),
which matches the 2048-byte CIF layout:

| CIF offset | Content | Loaded to |
|---|---|---|
| 0x000–0x01F | parameter block | 0x20008398 |
| 0x020 + i (i = 0…7) | calibration slot *i*: config-word index (address = 0x2000 + value). HC15P013A0: `01 02` → 0x2001 (IRC trim), 0x2002 (LVD trim), matching the `.dev` `[OTPOption1/2]` items | 0x20000976[i] |
| 0x028 + i | high nibble = MSB position, low nibble = bit count of the trim field (`0x56` → bits 5…0, `0x23` → bits 2…0) | 0x2000097E / 0x20000986 |
| 0x030 + 0x40·i | 26 half-words: **calibration set-up program** (target instructions executed through the "exec" command, e.g. `0x0400 0x19F2 0x040C 0x19F3 …` for 14-bit cores, `0xFA03 0x0480 0x66F1 …` for 16-bit cores) **[inf]** | 0x20008146 + 0x34·i |
| 0x064 + 0x40·i | 6 half-words: **trim-write program**; word 2 low byte ← trim, word 4 bits 5…0 ← trim >> 8 (`FUN_08021cf0`) | 0x200082E6 + 0xC·i |
| 0x7FC–0x7FF | 32-bit value (e.g. 0x00001C06, 0x0000403D, 0x00004885) **[?]** | 0x200008F8 |

The `.dev` files are INI text for the PC GUI (GBK comments): `[General] ChipID / ChipID_Addr (0x200B) / ChipType`,
`[ROM] Size / BitWidth / DummyBit`, RAM/stack/SFR lists for the simulator, `[EVOption]` and `[OTPOption]` option-word
addresses (0x2000… for A/B/C, 0x4000… for D) with bit fields, and calibration descriptors
(`CalibreType, UpperMax/Min, LowerMax/Min, Rul, Min, Max`) **[obs]**. The calibration descriptors are most likely
what the host packs into NOR 0x0820 (8 × 12 bytes: target count, tolerances, trim min/max → 0x20008358/78/88,
0x20000936…) **[inf]**. `DEV/Mcu.ini` only groups chips into GUI series (OTP: HC15=0, HC16=1, HC18=2, SQL=3;
MTP: HC18M=0, HC18E=1) — these TYPE values are **not** the `Choice` numbers **[inf]**.

### 3.3 NOR (offline image) layout, as read by `FUN_08011d00` **[obs]**

| NOR address | Content |
|---|---|
| 0x0000 (16 B) | header → 0x200083B8: flags byte (bit 1 program, bit 0 verify, bit 2 EEPROM, bit 5 serial number, bit 6 calibration …), code size, count limit; 0x0010 chip-name characters |
| 0x0020 (0x400 B) | config-word image (256 words for 0x2000…0x20FF) → 0x20007A86 |
| 0x0220 (32 B) | → 0x20008662 **[?]** |
| 0x0420 (0x400 B) | → 0x200045CC (driver-5 UART key data) |
| 0x0820 (0x85 B) | calibration descriptors |
| 0x4FDE (32 B) | → 0x20007A66: expected chip-ID byte (0x20007A83), config-word program mask (0x20007A76, 16 bits), code start (0x20007A78), code size (0x20007A7A) … |
| 0x5000–0x57FF | CIF (above) |
| 0x5800 (16 B) | EEPROM size, **entry-key seed** (→ 0x20000A88/0x20000A8C), VDD select for driver 5 (→ 0x20000A9D), handshake baud (0x20000A8E) … |
| 0x5810 | EEPROM data |
| 0x10000 + 0x400·k | code, 0x200 words per 0x400 bytes |
| 0x7FFFF | driver number (written by cmd 0x12 at address 0) |

---

## 4. USB command table (drivers 3 / 5 / 6)

Two request layouts are used **[obs]**:

- **L (long)**: `[0]=cmd [1..3]=address 24-bit LE [4]=length [5..]=data` — commands 0x12, 0x13, 0x16, 0x19, (0x26).
- **S (short)**: `[0]=cmd [1..2]=address 16-bit LE [3]=byte count [4..]=data` — commands 0x02, 0x03, 0x27, 0x43.
  For writes the firmware programs at **address + 1** (the host sends start−1; address 0xFFFF → first word 0) **[obs]**.

Replies are one 64-byte report built at 0x2000540C. "ack" below means `[0]=01`. Unlisted command bytes
(0x0C–0x11, 0x17, 0x1A–0x1F, 0x23–0x25, 0x28–0x34, 0x36–0x41, 0x44–0x6F, 0x71, 0x73, 0x75–0x8F, 0x91–0xED, 0xF0–0xFF)
produce **no reply** **[obs]**. A packet is processed only once (flag 0x200007B3).

| Cmd | Request | Driver 3 (`FUN_0801741c`) | Driver 5 (`FUN_08015548`) | Driver 6 (`FUN_08009290`) | Reply |
|---|---|---|---|---|---|
| 0x00 | — | wire cmd 0x12 (16-bit) / 0x05 (14-bit) + 4 clocks (`FUN_08011c0c`) | slow cmd 0x1C + 4 clocks | slow cmd 0x08, 3 ms, slow cmd 0x0D + 4 clocks | ack |
| 0x01 | 32-byte parameter block in bytes 1–32 | store, set mask | same | same | ack |
| 0x02 | S: write words | 0xEFEF or 0x8EF1–0x8FEF: ignored; else program n=byte3/2 words at addr+1 (`FUN_0800862c`) | 0xEFEF/0x8EF1–0x8FEF ignored; addr+1 = 0 → **erase** first (`FUN_08015478`); addr+1 ≤ 0x2000 → page program (`FUN_08015e78`), else config write (`FUN_0801666c`, single word) | 0xEFEF ignored; else `FUN_0800993a` | `01` ok / `00` busy-poll timeout (drv 3); drv 5/6 always `01` (routines return 0) |
| 0x03 | S: read | addr 0xEFF0 → ID word (0x2014 if width 16, else 0x200B), `[1]` forced 0; byte3=1 → one word without increment; else byte3/2 words | 0xEFF0 → ID at 0x4014 (`p[26]`=1) / 0x4020, `[1]`=0; byte3=1 single; else n words (`FUN_08015d88`) | 0xEFF0 → `00 00`; else `FUN_080098e0` | words LE from byte 0 (no status byte) |
| 0x04 | — | read check word 0x8005 (16-bit) / 0x1005; flag=1 if it equals 0x9555 / 0x1555 | read 0x10005, flag if 0x5555 | read 0xE005, flag if 0x5555 | `[0]`=0x20000A83 (0 after 0x03/0x07), `[1]`=flag (1 = match; else previous state & 0xDF) |
| 0x05 | `[1..2]` = 16-bit value | **4-slot record**: read slots 0x8001–4 (16-bit) / 0x1001–4; skip used slots (flag 0x8000 / 0x2000 set); stop if a used slot already holds the value; else program `flag|value` into the first free slot (`FUN_08011ae0`) | slots 0x10001–4, flag 0x2000, value 13 bits (`FUN_0801149e`) | slots 0xE001–4, flag 0x4000, value 14 bits (`FUN_08009182`) | `00` if fewer than 4 slots used, `03` if all 4 used |
| 0x06 | `[1..2]` value, `[5]` sub | `[5]`=2: reply `03` + 4 uninitialised stack bytes; else program **0** into every slot whose value matches (`FUN_08011a1c`) | same (`FUN_0801140c`) | same (`FUN_080090f0`) | `00` (or `03 xx xx xx xx`) |
| 0x07 | — | wire 0x50 / 0x01 + 4 clocks | slow 0x1B + 4 | slow 0x0C + 4 | `01` |
| 0x08 | — | 0x53 / 0x02 + 4 | 0x1D + 4 | 0x0E + 4 | ack |
| 0x09 | — | 0x11 / 0x0B + 4 | 0x1E + 4 | 0x0F + 4 | ack |
| 0x0A | — | as 0x00 | as 0x00 | as 0x00 | ack |
| 0x0B | — | nothing | nothing | 0x0F + 4 | ack |
| 0x12 | L: NOR write | addr 0: erase NOR 4 KB sectors 0x0000–0x4FFF, 32 KB block 0x8000, 64 KB block 0x70000, write driver number at 0x7FFFF; 0x5000: erase sector 0x5000; 0x6000: erase sectors 0x1C000/0x1D000; 0x10000: erase 32 KB blocks 0x10000/0x18000; then write byte4 bytes from byte 5 | same (driver number 5) | same (6) | ack |
| 0x13 | L: NOR read | read byte4 bytes | same | same | data from byte 0 |
| 0x14 | `[1..2]`, `[3]` | stores to 0x200007B8 / 0x200009A8 (never read elsewhere) | same | same | ack |
| 0x15 | same | same, replies the **stale** reply buffer | same | same | previous reply |
| 0x16 | L: read | byte4/2 words from addr (`FUN_08017dac`) | `FUN_08015d88` | `FUN_0801302e` (offline opcode set 0x03/0x1B) | words from byte 0 |
| 0x18 | `[2..3]` seed, `[4]`, `[7]` go, `[8]` off | PB10 low/PA6 high/PA7 in, `FUN_08017108(off=[8], seed=[2..3], p5=0, go=[7])`, PB10 floating | entry `FUN_08015134(vdd_sel, key, mode=p[26], flag=0)` | entry `FUN_08009064` (VPP + key) | ack (drv 3); `01` ok / `00` failed (drv 5/6) |
| 0x19 | L: write | program byte4/2 words from byte 5 at addr (no +1), then **VPP off**, 7 ms | same (uses driver 3's `FUN_0800862c` and param opcodes) | nothing | `03` ok / `00` fail; drv 6 `03` |
| 0x20 | `[1..2]` seed, `[8]` off | flag 0x200008F5=1, `FUN_08017108(off=[8], seed=[1..2], p5=0, go=1)`, LED green | `FUN_08015134(…, flag=1)`, LED green | **VDD-only entry** `FUN_08012fcc`, LED green | ack (drv 3); `01`/`00` |
| 0x21 | — | VPP off, VDD off | slow cmd 0x02, VPP off, VDD off | VDD off only | ack |
| 0x22 | — | `FUN_0802571c(p[0])`, 5 ms | VDD 3.3 V if 0x20000A9D=0 else 5 V | VDD 5 V | ack |
| 0x26 | `[1..2]` addr, `[4]` n | read n **data-EEPROM bytes** by executing target instructions (`FUN_0800850c`) | read byte4/2 words at addr+0x2000 | same (`FUN_080098e0`) | bytes / words from byte 0 |
| 0x27 | S: write | write byte3 **EEPROM bytes** at addr+1 (`FUN_08008584`) | program byte3/2 words at addr+1 (`FUN_08015e78`) | `FUN_0800993a` | drv 3: `00` ok / `01` error; drv 5 `00`; drv 6 `01` |
| 0x35 | — | 200 ms, `NVIC_SystemReset` (AIRCR = 0x05FA0004) | same | same | none |
| 0x42 | — | set 0x200008F7 → **start the standalone program routine** (slot 2) | same | same | `00`, later the routine's own reports |
| 0x43 | S | `FUN_08008798`: ignores the payload; exec cmd `p[25]`, 6 × (0x04F0, 0x1989), (0x04CD, 0x1982) each + 4 slow clocks + 10 µs, then data 0x3FFF | — | — | `01` |
| 0x70 | `[1]` | bit 3 → LED red (`FUN_08010f10(1)`), else green; `[1]&3`: 1 = VDD 3.3 V, 2 = 5 V, 0/3 = off; **`[1]`=0x0A = LED only** (driver 3 only) | same without the 0x0A exception | same | ack |
| 0x72 / 0x74 | — | — | — | — | `03` |
| 0x90 | — | **chip entry** (§5.1.1) | identical copy of driver 3's code | `FUN_08009064` (§5.3.1); result ignored | `22` |
| 0xEE | — | read ID word 0x2014 / 0x200B | ID at 0x4014/0x4020, `[1]`=0 | `[0]` = low byte of word 0x200B (offline opcodes), `[1]`=0 | word / byte |
| 0xEF | — | VPP off | VPP off | VPP off | ack |

---

## 5. Wire sequences

Notation: `C(x)` = command frame, `D(x)` = data frame, `R(c)` = read frame with command c, `+t` = delay.

### 5.1 Driver 3

#### 5.1.1 Entry 0x90 (all widths) **[obs]** (`FUN_0801741c` @0x08017AFE)

```
VPP on (level p[0])  [includes 5 ms settle]       +20 ms
VDD 5 V                                           +300 ms
if p[24] != 0:  C(p[24])  D(0x2AD5)
                                                   +40 ms
C(0x05) +10 µs  C(0x0A) +10 µs  C(0x3A) +10 µs  D(0x74A0)  +10 ms  C(0x0A)
reply 0x22
```
With a 5-bit command width 0x3A goes out as 0x1A; with 15-bit data 0x74A0 keeps 15 bits **[obs]**.

#### 5.1.2 Entry 0x18 / 0x20 = `FUN_08017108(off, seed, p5, go)` **[obs]**

```
VPP off, 5 ms, VDD off, 5 ms                       (FUN_080170c8, ≈70 ms in total)
if off != 0: stop (= power-down only)
width == 16:
    VDD 5 V +5 ms, VPP on (p[0]) +1 ms             (VDD first)
    if go:  C(p[24]) D(0x2AD5) +10 ms  C(0x05) +10 µs  C(0x0A) +10 µs  C(0x3A) +5 µs
            D( p5 & 8 ? 0x74A0 : key(seed) )
width != 16:
    VPP on +5 ms, VDD 5 V +5 ms                    (VPP first)
    if go:  C(0x0D) +10 ms
            if 0x200008F5 == 0 (cmd 0x18, not 0x20): slow C(0x0A)
```
`key(seed)` (13-bit bit permutation, then XOR) — also stored at 0x20000A98 **[obs]**:
```
k = ((s & 0x0007) << 10) | ((s & 0x01C0) << 1) | ((s & 0x0038) << 1)
  | ((s & 0x1000) >> 9)  | ((s & 0x0E00) >> 9);
key = k ^ 0x1B65;
```
The standalone routine enters with `key(seed)` for programming and with 0x74A0 (`p5 = 8`) for the verify pass **[obs]**
→ 0x74A0 = read/verify entry, seeded key = program entry **[inf]**. The seed comes from NOR 0x5800 (host-supplied).

Before entering, the 16-bit standalone flow also runs `FUN_08009f88` **[obs]**: VPP off, VDD off, VDD 5 V +6 ms,
VPP level 2 +15 ms, [C(p[24]) D(0x2AD5)] +10 ms, C(5) C(0x0A) C(0x3A) D(0x74A0) +10 ms, C(0x0A), then six
instruction words (0, 0, 0x0408, 0x76F1, 0, 0) via `FUN_080123a8`, D(0) + 4 clocks + D(0xFFFF), VPP off; it then reads
0x2014 (must be ≠0, "chip present") and 0x2002 (high byte must be 0x40–0x7F and low byte ≥0x80, else error 0x2E).

#### 5.1.3 Read **[obs]** (`FUN_08017dac`, single word `FUN_08017c4c`)
```
C(p[16]) +10 µs D(addr)
repeat n: +10 µs R(p[19]) → word;  if not last: +10 µs C(p[21])
```

#### 5.1.4 Program **[obs]** (`FUN_0800862c`; standalone `FUN_080183c8` is the same without the final-word test)
```
C(p[16]) +10 µs D(addr) +10 µs
repeat n:
    C(p[17]) +10 µs D(word) +10 µs C(p[22]) +10 µs
    busy-poll (§2.4): clock until PGD went high and back low, max 27000 clocks → fail
    +10 µs; if not last: C(p[21]) +10 µs
```
No separate verify in the online command; the host reads back with 0x03/0x16.

Config words 0x2000 + i (i < 16, selected by the 16-bit mask at 0x20007A76, plus the 4 serial-number words and one
extra word) are programmed with the same algorithm, one load-address per word (`FUN_08018504`) **[obs]**.

#### 5.1.5 4-slot record (cmd 0x05 / 0x06) **[obs]**
Slot write: `C(p[16]) D(slot) C(p[17]) D(flag|value) C(p[22]) C(p[23])` with 10 µs gaps, **no busy poll**.
Programming "flag|value" into the first slot whose flag bit is clear only makes sense if unprogrammed cells read 0
in this area **[inf]**; cmd 0x06 writes 0 into matching slots, which would be a no-op on such cells **[?]**. A plausible
reading is a 4-time-programmable bank counter / checksum log for MTP parts **[inf]**.

#### 5.1.6 Data EEPROM through instruction execution (cmds 0x26 / 0x27, 16-bit cores) **[obs]**
Read byte (`FUN_0800850c`), for each byte:
```
C(0x0A) +10 µs
10 words, each D(w) + 4 clocks: 0000 0000 0480 76B8 (0400+addr) 66BA 0401 76B8 0000 0000
D(0) + 4 clocks + D(0xFFFF)
C(0x39) +10 µs D(0x40B9) +10 µs R(0x56) → byte
```
Write byte (`FUN_08008584`): words `0000 0000 0484 76B8 (0400+data) 66B9 (0400+addr) 66BA 0402 76B8 0000 0000`, then
poll `C(0x39) D(0x40B8) R(0x56)` while bit 1 is set (2000 polls budget for the whole call); bit 3 set → error; 5 ms
per byte. Read as 16-bit instructions: `0x04nn` = load literal nn, `0x76rr`/`0x66rr` = store to SFR rr, `0x40rr` = load SFR
rr; SFR 0xB8 = EEPROM control (0x80/0x84 mode, bit 0 RD, bit 1 WR busy, bit 3 error), 0xB9 = data, 0xBA = address
**[inf]**. Opcodes 0x0A / 0x39 / 0x56 equal the C-family exec (byte 25) and read (byte 19) opcodes **[obs]**.

#### 5.1.7 Standalone algorithm (`FUN_08016818`) **[obs]**
1. Reload the NOR image (`FUN_08011d00`) and check it (`FUN_08017e08`, `FUN_0801730c`); count limit (error 0x0F).
2. 16-bit chips: `FUN_08009f88` pre-check (above).
3. Up to **3 attempts**: entry with `key(seed)` → read ID (0x2014/0x200B) and compare its low byte with the image's
   expected ID (0x20007A83; error 0x0C after 3 failures) → calibration pre-check `FUN_08011c70` → **calibration**
   (flag bit 6): per slot, VDD 5 V/3.3 V, exec cmd `p[25]`, run the 26-word set-up program, then adjust the trim with the
   6-word trim program while counting the chip's clock on PGD (`FUN_0801170c`, `FUN_080225b0`, `FUN_0800c0ec`); merge
   the trim into the config image → re-enter → program code in 0x200-word blocks (`FUN_080183c8`) → config words
   (`FUN_08018504`) → optional EEPROM (flag bit 2) → re-enter with **0x74A0** → verify code (`FUN_08018280`, 0x200-word
   blocks) → 16-bit: re-read 0x2002, must be unchanged → verify config (`FUN_08017210`) → optional EEPROM verify.
4. VPP off, VDD off, 200 ms. Report `00` (+ 8 serial-number bytes if enabled) or `01 <code>`: 0x03 program/blank,
   0x04 verify, 0x05 calibration, 0x06 config, 0x08 serial area not blank, 0x0A EEPROM, 0x0C ID, 0x0F count limit,
   0x2E factory word **[obs]** (meanings partly **[inf]**).

### 5.2 Driver 5 (MTP without VPP)

#### 5.2.1 Entry `FUN_08015134(vsel, ?, keyword, ?, mode=p[26], flag)` **[obs]**
`vsel` = 0x20000A9D (0 → 3.3 V, else 5 V; from the stored NOR image, not from cmd 0x01!) **[obs]**.
```
VDD off (+50 ms) +50 ms
mode 2:  VDD on, SCK high 2 ms, SCK low 10 ms, VDD off (+50) +10 ms, VDD on
         repeat ≤100: +4 ms, 25-bit D(0xFAC35F) +10 µs, 26-bit D(0xFFFFFF) +10 µs, C(0x01) +10 µs,
                      read16 == 0x5555 ? done
         if ok and flag==0: +10 µs C(0x19)
mode 0:  VDD on;
         if no handshake data (always online): SCK high 2 ms, SCK low, +50 ms
         else (stored image): +300 ms, SCK high, +500 ms, ≤2 × { send 3 bytes as UART frames on SCK
              (start 0, 8 data LSB-first, stop 1; 104/52/26 µs per bit), receive 3 bytes on PGD, compare }, SCK low
         VDD off (+50) +10 ms
mode 0/1: VDD on (3.3 V only if vsel==0 and mode!=1, else 5 V)
         repeat ≤1000: +1 ms, C(0x00), 16-bit D(0xAC35), +25 µs, C(0x01) +10 µs, read16 == 0x5555 ? done
         mode 0, flag 0: C(0x19)
         mode 0, flag 1: nothing more
         mode 1, flag 1: C(0x19) C(0x1A) C(0x14) D(keyword & 0xFFFF) C(0x14) D(keyword >> 16)
         mode 1, flag 0: C(0x19) C(0x1A) C(0x14) D(0x74A0) C(0x14) D(0x6AD5)
```
All commands here are slow frames with `p[10]` bits; gaps are 10 µs. Online, `keyword` = 0x20000A8C:0x20000A88 (from
NOR 0x5800 or driver 3's cmd 0x18) **[obs]**.

#### 5.2.2 Read **[obs]** (`FUN_08015d88`, single `FUN_08015e38`)
`C(0x04) D(addr)`, per word: `C(0x06) read16 C(0x05)` (10 µs gaps). Addresses ≥0x10000 transmit bit 16 (18-bit frame)
— the 4-slot record lives at 0x10001–0x10005 **[obs]**.

#### 5.2.3 Program code — 16-word page **[obs]** (`FUN_08015e78`)
```
per page of 16 words:
  C(0x17) C(0x18) C(0x13) C(0x04) D(0)
  per word: [C(0x05) if not first] C(0x14) D(word) C(0x15) C(0x16)
  C(0x07) C(0x0E) C(0x04) D(page address) C(0x0F) +1500 µs C(0x10) +150 µs C(0x11) C(0x12)
```
#### 5.2.4 Erase **[obs]** (`FUN_08015478(addr)`)
`C(0x07) C(0x08) C(0x04) D(addr) C(0x0F) +2500 µs C(0x10) +150 µs C(0x11) C(0x12)`; called with 0 (code) and 0x2000
(data area) by the standalone routine.
#### 5.2.5 Config word **[obs]** (`FUN_0801666c(addr, word)`)
Erase step: `C(0x17) C(0x18) C(0x13) C(0x04) D(addr) C(0x14) D(0) C(0x15) C(0x16) C(0x07) C(0x0A) C(0x04) D(0x4000)
C(0x0F) +2500 µs C(0x10) +150 µs C(0x11) C(0x12)`, then the same with `D(word)`, `C(0x0E)` and **3500 µs**.
Read-back of the config row: `FUN_08015d88(0x4000, …, 0x40)` twice and compared (stability check) **[obs]**.

So in this opcode set: 0x04 load address, 0x05 increment, 0x06 read, 0x14 load latch data, 0x15/0x16 latch, 0x17/0x18/0x13
prepare latches, 0x07 + {0x08 erase, 0x0A config erase, 0x0E program}, 0x0F start HV, 0x10 stop HV, 0x11/0x12 finish
**[inf]** (names from usage).

#### 5.2.6 Standalone (`FUN_08014584`) **[obs]**
Entry → config row read twice and compared → ID compare (0x4014/0x4020 vs 0x20007A83) → mode 1: words 0x4008/0x4009
must equal the key words (error 0x14) → erase (0x2000 if EEPROM, then 0) → program pages → config (`FUN_08012e70`) →
EEPROM → config verify (`FUN_08016570`, rewrite once with `FUN_08013110`) → code verify (`FUN_0801648c`); up to 5
attempts; mode 2 ends with `C(0x14) D(0xA5A5) C(0x02)`.

### 5.3 Driver 6

#### 5.3.1 Entry 0x90/0x18 (`FUN_08009064`) **[obs]**
```
VPP off (+10 ms), VDD off (+50 ms) +10 ms
VPP on level 3 (≈5.5 V) +50 ms, VDD 5 V +100 ms
repeat ≤1000: +1 ms, slow C(0x00), 16-bit D(0xAC35) +25 µs, C(0x01) +10 µs, read16 == 0x5555 ? done
ok: +10 µs C(0x0A)
```
#### 5.3.2 VDD-only entry 0x20 (`FUN_08012fcc`) **[obs]**
```
VDD off (+50 ms) +10 ms, VDD 5 V
repeat ≤100: 6-bit C(0x00) +10 µs D16(0xAC35) +200 µs 6-bit C(0x1E) +10 µs read16 (no extra clocks) == 0x1555 ? done, +1 ms
```
#### 5.3.3 Online read/program (param command width) **[obs]**
Read: `C(0x02) D(addr) C(0x05) read16`, next words `C(0x03) C(0x05) read16` (no delays).
Program (`FUN_0800993a`): `C(0x02) D(addr) C(0x04) D(w) C(0x06) C(0x07)`, next words `C(0x03) C(0x04) D(w) C(0x06) C(0x07)`
— no delays between frames, so the programming time is whatever the chip times itself **[inf]**.
#### 5.3.4 Offline / ID command set (fixed 6-bit commands, 14-bit+parity data) **[obs]**
- Read word (`FUN_08013054`): `C6(0x03) +10 µs D(addr) +10 µs C6(0x1B) +10 µs read16`.
- Program word (`FUN_080137f4`): `C6(0x03) D(addr) C6(0x14) D(w) C6(0x17) +100 µs C6(0x18)`.
- Standalone flow (`FUN_08008d04`): VDD-only entry → `C6(0x0A)` → read 0x2001; if its low 7 bits are all 1 (untrimmed) and
  calibration is enabled: IRC trim by binary search over 0…0x7F (`FUN_08012f1c`, target count 0x26F–0x273), re-enter →
  **VPP level 3, 5 ms, C6(0x12), VPP level 2 (≈8.9 V), 2 ms** → program code blocks → config 0x2000, 0x2002, 0x2008,
  0x2009 and 0x2001 = 0x3F80 | trim → **VPP level 3, C6(0x1D), VPP off, 20 ms** → verify code and config.

---

## 6. Minimal re-implementation recipe (driver 3, 16-bit C family, e.g. HC18P132L) **[inf]**

Any MCU with three GPIOs (PGC, PGD bidirectional with pull-down when reading, and a level shifter at target VDD), a
switchable 5 V VDD and an 8.5–8.9 V VPP:
```
param: cmd_bits=8, frame_bits=18, width=16, A=0x59 D=0x5A RD=0x56 INC=0x5C BEG=0x1D END=0x1E ENTRY=0x18
send(bits,n): for i<n: PGD=bit i; PGC=1; ~0.5 µs; PGC=0; ~0.5 µs;  PGD=0
data(v): send(v | parity16(v)<<16, 18)
read(cmd): send(cmd,8); 10 µs; PGD input pull-down; for i<16: PGC=1; ~0.5 µs; PGC=0; bit i = PGD; ~0.5 µs
           two more clocks; PGD output low
enter_verify(): VPP on; 20 ms; VDD 5 V; 300 ms; send(ENTRY,8); data(0x2AD5); 40 ms;
                send(0x05,8); 10 µs; send(0x0A,8); 10 µs; send(0x3A,8); 10 µs; data(0x74A0); 10 ms; send(0x0A,8)
enter_program(seed): VDD 5 V; 5 ms; VPP on; 1 ms; send(ENTRY,8); data(0x2AD5); 10 ms;
                send(0x05,8); send(0x0A,8); send(0x3A,8) (10 µs gaps); data(key(seed))
read n words at a: send(A); data(a); each: read(RD); send(INC)
program: send(A); data(a); each: send(D); data(w); send(BEG); clock until PGD rose and fell (≤27000 clocks); send(INC)
```
The 0x74A0 entry is used by the vendor before every read; whether plain programming also works after it is not
known **[?]**.

---

## 7. Open questions

1. Authoritative `Choice` number per chip (HC-Programmer.exe), in particular for families E/F (driver 1?) and the
   14-bit C chips (driver 6?).
2. Real SCK timing of the fast and slow frames (logic analyser on P2 TCK/TDO); setup/hold the chips need.
3. Which P2 pin carries **PCK**, and what PB10 low / PA6 high / PA7 input during driver-3 cmd 0x18 do (mode pin held
   low during power-up? buffer enable?).
4. Meaning of driver-3 wire commands 0x12/0x05 (cmd 0x00), 0x50/0x01, 0x53/0x02, 0x11/0x0B (cmds 0x07–0x09) and of
   driver 5's 0x1B–0x1E, driver 6's 0x08/0x0C–0x0F — probably erase/blank/reset variants.
5. Blank state of the OTP arrays and of the 4-slot record area; what the value written by cmd 0x05 is (checksum?
   bank number?) and why cmd 0x06 writes 0.
6. Origin of the entry-key seed (NOR 0x5800 / cmd 0x18 bytes 2–3): per chip constant, per customer, or derived from the
   code checksum?
7. Parameter bytes 1, 2, 3, 14, 15, 18, 20 (driver 1 only?) and CIF 0x7FC.
8. Whether the PC software uses 0x12 + 0x42 (standalone routine) for every programming run, or the 0x02/0x19
   primitives.
9. Correct the existing notes: 0x90 turns VPP on before VDD; PC13/PC14 are not used by drivers 3/5/6; cmd 0x00 sends a
   wire command rather than only resetting state.
