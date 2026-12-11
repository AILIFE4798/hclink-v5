# HC-LINK V5 — drivers 1, 3, 5, 6: Holychip OTP / MTP parts (serial programming with VPP)

Tags: **[obs]** firmware code/data, RAM dump, vendor chip files · **[inf]** inferred · **[?]** unknown.
Nothing in this chapter was tested on a chip. Function names = application addresses (base 0x08005000).
"p[n]" = OUT report byte n, "q[n]" = byte n of the 32-byte parameter block (RAM 0x20008398 + n).
Host side: [10-host-protocol.md](10-host-protocol.md) §6. Power pins: [01-hardware.md](01-hardware.md) §3.

## 1. Which chip uses which driver **[obs]**

HC-Programmer picks the driver (host 0x48ce20): OTP series → `Choice 1`, MTP series → `Choice 3`; an MTP chip
whose `.dev` has `[SpecialChips] ishc18m003a = 1` → `Choice 5`; an OTP chip with `isHc18p123b1 = 1` → `Choice 6`.

| Driver | Series | Chips (`DEV/OTP|MTP/CIF`) | Parameter family (§3.1) |
|---|---|---|---|
| **1** | OTP | every `DEV/OTP` part except the two below: HC15P013A0/A1, HC15P121B1/E2, HC16P012A0 (A); HC16P100B1/122A1/122B1, HC18P023L/121L/122L/123L/132L–134L/235L, SQ51x, SQL5810/11/5820/22, HE235L, HC18P110A0/B0/L, 111L, 113L, 117L, 120W1, 127L, SQ111L, DS5018 (C); HC18P010A/S, 011S, 110, 110S–114, 120–124, 123S, SQ013S, SQ2711/L/S (E); HC16P013/013A0/015A0/015B0, HC18E020L, HC18P010L/013L/015A0/015B0/018A0/020L, SQ013/013L/015L/016L/24041A/501A (F) | A, C, E, F |
| **6** | OTP, `isHc18p123b1` | HC18P023B1, HC18P123B1 | A (14-bit) |
| **3** | MTP | `DEV/MTP` parts without the flag: HC18M121B1/E2, HC18M5820/5821, HC18M8110/8111, HC18E121A1 (B); HC18M002/003/301D–303D/401/5823/5830/5833/602/603/8120/9100 (C) | B, C |
| **5** | MTP, `ishc18m003a` | HC18M003A, 0341, 301F/302F/303F, 5830A, 5831B, 584xA, 8130, 9130, 9229, 9230, HC18E8136/9120/9130 | D |

The four drivers share one mechanism: the 32-byte parameter block loaded with command `01` (or from the NOR image),
the same opcode slots (load address q[16], load data q[17], begin q[22], end q[23], entry q[24]), the entry data word
0x2AD5, the VPP level in q[0] and the same NOR image layout **[obs]**. Driver 1 and driver 3 are separate code copies
(driver 1 0x08013xxx–0x08019xxx with the param-driven "generic" frames; driver 3 with fast fixed frames). Driver 5
reuses driver 3's image loader (`FUN_08012260`) and driver 3's program routine for `19`; driver 6 reuses driver 1's
loader (`FUN_08018e0c`) **[obs]** — matching the MTP/OTP pairing above.

Evidence: the RAM dump was taken with driver 3 selected and the HC18M121B1 (MTP, B) block at 0x20008398 (= its `.cif`
bytes 0–31); the `SpecialChips` flags (grep of `DEV/*/CH_DEV/*.dev`) select exactly the D-family blocks (q[26] read only
by driver 5) for driver 5. HC18M9120 has a D-family `.cif` but no `.dev`, so it is not selectable **[obs]**.

## 2. Physical layer

### 2.1 Pins **[obs]**

| Signal | MCU | P2 | Chip pin (wiring sheets) |
|---|---|---|---|
| clock | **PC5**, push-pull, idles low | TCK | PGC **[inf]** |
| data | **PC8**, push-pull out; for reads input with **pull-down** (CRH nibble 8, ODR bit cleared); driven low after every frame | TDO | PGD **[inf]** |
| direction | **PC9**: 1 = target → MCU while reading | — | — |
| VDD | PC6/PA1/PA2/PB6/PB12/PB9/PC0 + pot 0x2F | VDD | VDD |
| VPP | PC7 enable, PA3/PB7 path, PB13/14/15 level, VPP pot on PC13 (SDA)/PC14 (SCL) | VPP | VPP |
| driver 3 `18` only | PB10 driven low during entry, PA6 high, PA7 input; PB10 floats afterwards | PB10 = TX | PCK? **[?]** |
| calibration | PC8 input + timer edge count (TIM2/TIM3 capture, IRQ28/29), PA6 high (driver 1 if q[1] bit 0) | | PGD carries the chip clock **[inf]** |

The vendor wiring sheets (`PIN/*.pdf`) label chip pins PGC, PGD, PCK, VPP, VDD, GND (48-pin ZIF adapter); the P2 pin
that carries PCK is not shown **[?]**. PC13/PC14 are the VPP potentiometer's I²C bus, not target signals.

### 2.2 Power routines **[obs]**

| Function | Action | Built-in delay |
|---|---|---|
| `FUN_080253fc` | VDD 3.3 V mode (pot 0x2F ← 0x7F) | ≈ 0.5 ms **[inf]** |
| `FUN_08025480` | VDD 5 V mode (pot ← 0x5A) | ≈ 0.5 ms |
| `FUN_080256d8` | VDD off | **50 ms** |
| `FUN_0802571c(x)` | x ≠ 0 → 5 V; x = 0 → pot ← 0x40 (lower VDD **[?]** level) | ≈ 0.5 ms |
| `FUN_08025c44(level)` | VPP on: PA3 = 1, level pin (1/other → PB14 + pot2 0x45 ≈ 8.5 V; 2 → PB13 + 0x42 ≈ 8.9 V; 3 → PB15 + 0x7F ≈ 5.5 V), PC7 = 1, write pot2, **5 ms**, PB7 out, PA3 = 0, PB7 = 0 | 5 ms |
| `FUN_08025c04` | VPP off: PC7 = 0, PB7 high, PA3 = 1 | **10 ms** |
| `FUN_08025e54(order,d1,d2)` | order ≠ 0: VPP on, d2 ms, VDD 5 V, d1 ms; order = 0: VDD first | |
| `FUN_08025e18(order,d1,d2)` | order ≠ 0: VPP off, d2 ms, VDD off, d1 ms; else reverse | |

Delays: `FUN_08008a54(n)` n ms, `FUN_08008a98(n)` n µs (SysTick HCLK/8), `FUN_08008ad4(n)` n µs (HCLK),
`FUN_0800684a(1)` ≈ 0.3 µs **[inf]**. HCLK = 72 MHz.

### 2.3 Bit-level frames **[obs]**

All frames are **LSB first**; data changes while the clock is low; one clock = high then low; data driven low at the
end of each frame. Read bits are sampled right after the falling edge, so the chip drives a bit after the rising edge
and holds it past the falling edge **[inf]**. Two speeds:
**fast** ≈ 1 µs per bit (≈ 0.8–1 MHz), **slow** ≈ 2.5 µs per bit (1 µs high, 1 µs low + overhead, ≈ 400 kHz) **[inf]**.

| Frame | Function | Speed | Bits |
|---|---|---|---|
| command | `FUN_08018194` (driver 3) | fast | q[10] bits; mask `(m & 0x7F) << 1` → bits ≥ 8 always 0 |
| command | `FUN_08019720` (drivers 1, 5, 6, some driver-3 paths) | slow | q[10] bits, same rule |
| command | `FUN_08013690` (driver 6 offline) | slow | fixed 6 bits |
| data | `FUN_08018200` (driver 3) | fast | q[12] bits of `v | parity16(v)<<16` (even parity of bits 0–15 at bit 16; sent only if the frame is ≥ 17 bits) |
| data | `FUN_0801978c` / `FUN_080161c0` (generic, driver 1 …) | slow | q[12] bits of `v << q[8]`, parity: q[13] = 0 none, 2 at bit q[9], 1 at bit q[9]+1 (other values send all zeros — bug) |
| data | `FUN_080136f0` (driver 6 offline) | slow | 16 bits: 14-bit v with even parity of bits 0–15 forced into **bit 14** |
| data 16 / 25 / 26 bits | `FUN_08016088` / `FUN_08016108` / `FUN_08016164` | slow | keys 0xAC35, 0xFAC35F, 0xFFFFFF |
| 4 idle clocks | inline | fast | after "simple" commands and after each word in `FUN_08021ca0` |
| read | `FUN_080182e8(cmd)` (driver 3) | fast | cmd, 10 µs, release; **15 clocks if width 14, else width clocks**; +2 clocks if width 16; result `& (0xFFFF >> (16−width))` |
| read | `FUN_080198fc(cmd)` (driver 1) | slow | cmd, release; 16 clocks (15 if width 14 and chip byte 0x20007A80 high nibble ≠ 0xF); +2 clocks if parity; result `(bits >> q[8]) & mask` |
| read | `FUN_08015cd0()` (drivers 5, 6) | slow | 16 clocks + 2 extra, no mask |
| read | `FUN_08013600()` (driver 6 offline) | slow | 16 clocks, no extra |

**Busy poll after BEGIN (driver 3, `FUN_0800862c`/`FUN_080183c8`/`FUN_08018504`)**: release PGD; repeat {SCK high,
≈ 0.3 µs, sample PGD (high → "seen high"; low after "seen high" → done), SCK low, ≈ 0.3 µs}; one extra clock after
done; > **27000 clocks** (≈ 30 ms **[inf]**) → fail. The chip is clocked through its programming pulse and signals the
end with a high → low edge on PGD.

## 3. The 32-byte parameter block

`01` + 32 bytes → q[0..31] at 0x20008398, and the read mask 0x2000091A = `0xFFFF >> (16 − q[9])` **[obs]** (drivers
1/3/5/6 identical). The standalone cycle loads it from NOR 0x5000. Every `.cif` file starts with exactly this block.

| q | Meaning | Used by |
|---|---|---|
| 0 | **VPP level**: 0/1 ≈ 8.5 V, 2 ≈ 8.9 V, 3 ≈ 5.5 V; for cmd `22`: ≠ 0 → VDD 5 V, 0 → pot 0x40 | all |
| 1 | bit 0: PA6 high during calibration | 1 |
| 2 | **program-pulse unit** u: pulse = try × (u+1) × 5 µs | 1 (`FUN_08019a48`) |
| 3 | **entry mode** (§6.1) | 1 (`FUN_080141b0`, `FUN_080140d8`) |
| 4–7 | 0 in all CIFs | — |
| 8 | **data shift** (start bits before the data) | generic frames |
| 9 | **word width** (14 or 16) | all |
| 10 | **command bit count** (5, 6 or 8) | all |
| 11 | 0 | — |
| 12 | **data frame bit count** (15, 16 or 18) | all |
| 13 | **parity mode**: 0 none, 2 at bit width, 1 at bit width+1 (reads take 2 extra clocks) | generic frames |
| 14, 15 | "boost" pattern: q[14] bits of ones except bit q[15]−1, sent after 3 failed program tries (then 3 more tries) | 1 (`FUN_080187b0`) |
| 16 | opcode LOAD ADDRESS | 1, 3 |
| 17 | opcode LOAD DATA | 1, 3 |
| 18 | opcode **[?]** (= read in A/B) | 1 (`FUN_08014008`) |
| 19 | opcode READ (driver 3 read; driver 1 verify) | 1, 3 |
| 20 | opcode READ for dumps (cmd `16`) | 1 (`FUN_080192c4`) |
| 21 | opcode INCREMENT ADDRESS | 3 |
| 22 | opcode BEGIN PROGRAMMING | 1, 3 |
| 23 | opcode END PROGRAMMING | 1, 3 |
| 24 | opcode ENTRY (sent before data 0x2AD5; 0 = skip) | 1, 3, 5 |
| 25 | opcode EXECUTE instruction (calibration programs, cmd `43`) **[inf]** | 3, calibration |
| 26 | **driver-5 entry mode** 0/1/2; also ID address (1 → 0x4014, else 0x4020) | 5 |
| 27–31 | 0 | — |

### 3.1 Parameter families in the vendor CIFs **[obs]**

| Family | q[0..3] | q[8..13] shift, width, cmd bits, –, frame, parity | q[16..26] addr data 18 read 20 inc begin end entry exec mode | Driver |
|---|---|---|---|---|
| **A** | `01 00/01 0e 01/03` | `00 0e 05 00 0f 00` | `03 04 0b 0b 0b 06 07 08 0d 09 00` | 1 (6 for HC18P023B1/123B1) |
| **B** | `01 01 0d 00` | `00 0e 06 00 0f 00` | `03 04 0c 0c 0c 06 07 08 0d 09 00` | 3 |
| **C** | `01/02 00/01 0d 00` | `00 10|0e 08 00 12 02` | `59 5a 1b 56 1b 5c 1d 1e 18 0a 00` (SQ2711L/SQ511B: q[18] = 0x17) | 1 (OTP) / 3 (MTP) |
| **D** | `01 01 0d 00` | `00 10 06 00 12 00` | `59 5a 1b 56 1b 5c 1d 1e 18 0a 00|01|02` | 5 |
| **E** | `00 00 20 00` / `00 01 20 00` | `01 0e|10 06 00 10 00` | `09|19 0a|1a 0b|1b … 00 1a|0a 00` | 1 |
| **F** | `01|02 00 0e 00` | `01 0e 06 00 10 00` | `09 0a 16 16 16 0c 0d 0e 18 1a 00` | 1 |

Families E/F use a data shift of 1 (start bit), which only the generic frames honour — consistent with driver 1.
C opcodes truncated to 6 bits (0x59 → 0x19, 0x5A → 0x1A, …) give the E set; driver 6's offline opcodes
0x1B/0x1D/0x1E/0x18/0x0A equal C bytes 18/22/23/24/25 → one opcode space with an optional 2-bit prefix **[inf]**.

### 3.2 CIF file = NOR image 0x5000–0x57FF **[obs]**

| CIF offset | Content | RAM |
|---|---|---|
| 0x000–0x01F | parameter block | 0x20008398 |
| 0x020 + i (i < 8) | calibration slot i: config-word index (address 0x2000 + value); HC15P013A0 `01 02` = 0x2001 IRC trim, 0x2002 LVD trim | 0x20000976 |
| 0x028 + i | high nibble = MSB position, low nibble = bit count of the trim field | 0x2000097E / 0x20000986 |
| 0x030 + 0x40·i | 26 half-words: calibration **set-up program** (target instructions run through EXECUTE) **[inf]** | 0x20008146 + 0x34·i |
| 0x064 + 0x40·i | 6 half-words: **trim-write program** (word 2 low byte ← trim, word 4 bits 5..0 ← trim >> 8, `FUN_08021cf0`) | 0x200082E6 + 0xC·i |
| 0x7FC–0x7FF | u32 (e.g. 0x00001C06) **[?]** | 0x200008F8 |

## 4. NOR offline image (drivers 1/3/5/6) **[obs]** (`FUN_08011d00`)

| NOR | Content |
|---|---|
| 0x0000 (16 B) | header → 0x200083B8: flags (bit 0 verify, bit 1 program, bit 2 EEPROM, bit 5 serial number, bit 6 calibration …), code size, count limit; 0x0010 chip-name characters |
| 0x0020 (0x400) | config-word image (256 words for 0x2000–0x20FF) → 0x20007A86 |
| 0x0220 (32) | → 0x20008662 **[?]** |
| 0x0420 (0x400) | → 0x200045CC (driver-5 UART handshake data) |
| 0x0820 (0x85) | calibration descriptors (8 × 12 bytes: target count, tolerances, trim min/max) **[inf]** |
| 0x4FDE (32) | → 0x20007A66: expected chip-ID byte (0x20007A83), config program mask (0x20007A76), code start/size |
| 0x5000–0x57FF | CIF (§3.2) |
| 0x5800 (16) | EEPROM size, **entry-key seed** (→ 0x20000A88/0x20000A8C), driver-5 VDD select (0x20000A9D), handshake baud (0x20000A8E) |
| 0x5810 | EEPROM data |
| 0x10000 + 0x400·k | code, 0x200 words per 0x400 bytes |
| 0x7FFFF | power-on driver index (written by cmd `12` at address 0) |

NOR erases done by cmd `12` before writing, per start address **[obs]**:

| Start address | Driver 1 (`FUN_08019d40`) | Drivers 3/5/6 |
|---|---|---|
| 0x000000 | 4 KB sectors 0x0000–0x4FFF, 32 KB block 0x8000, 64 KB block 0x70000, then **`01` → 0x7FFFF** | same, then **`03`/`05`/`06` → 0x7FFFF** |
| 0x005000 | sector 0x5000 | sector 0x5000 |
| 0x01CC00 (drv 1) / 0x006000 (drv 3/5/6) | sectors 0x1C000, 0x1D000 | sectors 0x1C000, 0x1D000 |
| 0x010000 | 32 KB block 0x10000 | 32 KB blocks 0x10000 and 0x18000 |

## 5. USB command sets

Layouts: **L** = `cmd a0 a1 a2 n data…` (24-bit LE, data from p[5]); **S** = `cmd aL aH n data…` (16-bit LE, data from
p[4]; for writes the firmware programs at **address + 1**: the host sends start − 1, 0xFFFF → word 0) **[obs]**.
Each packet is processed once (flag 0x200007B3); reply = one 64-byte report from 0x2000540C (stale beyond the written
bytes).

### 5.1 Driver 1 (`FUN_08019d40`, switches on p[0]) **[obs]**

| Cmd | Request | Action | Reply |
|---|---|---|---|
| `01` | `01 q[0..31]` | load parameter block | `01` |
| `02` | — | clear run flag 0x200008F6 | `01` |
| `03` | — | clear 0x20000A83 and 0x200008F6 | `01` |
| `04` | `04 m` | m ≠ 2: 0x20000A83 = 0x200008F6 = 1 | `01 01` |
| `06` | p[5] = 2 | — | `03` + 4 undefined bytes (length 5), then `01` |
| `12` | L | NOR write (erases §4) | `01` |
| `13` | L | 2 ms, NOR read | raw data from r[0] |
| `14` | `14 vL vH c` | v → 0x200007B8, c → 0x200009A8 (calibration target **[inf]**) | `01` |
| `15` | as `14` | same | stale report |
| `16` | `16 aL aH x n` | 2 ms, read n/2 words at a (`FUN_080192c4`, opcodes q[16] + q[20]) | words LE from r[0] |
| `20` | `20 b1..b5` | p[1..5] → 0x200008F0; chip entry per q[3] (§6.1); then **VPP off** (VDD stays) | `01` |
| `21` | — | exit: VPP off, 10 ms, VDD off, 30 ms (`FUN_08025e18(1,30,10)`) | `01` |
| `22` | — | `FUN_0802571c(q[0])`, 5 ms | `01` |
| `24` | — | VPP on (level q[0]), 157 ms | `01` |
| `35` | — | 200 ms, `NVIC_SystemReset` | none |
| `42` | — | reply, then start one standalone cycle (§7) | `00`, later the cycle's report |
| `70` | `70 f` | LED: bit 2 then **bit 3 (wins): 1 → red, 0 → green** (opposite of driver 0); VDD f & 3: 1 → 3.3 V, 2 → 5 V, else off | `01` |
| `72` / `74` | — | — | `03` (length 21 / 9) |
| others (incl. `26`) | | — | **no reply** |

### 5.2 Drivers 3 / 5 / 6 (`FUN_0801741c` / `FUN_08015548` / `FUN_08009290`, switch on p[0]) **[obs]**

Unlisted command bytes produce **no reply**.

| Cmd | Request | Driver 3 | Driver 5 | Driver 6 | Reply |
|---|---|---|---|---|---|
| `00`, `0A` | — | wire cmd 0x12 (16-bit) / 0x05 (14-bit) + 4 clocks | slow 0x1C + 4 | slow 0x08, 3 ms, slow 0x0D + 4 | `01` |
| `01` | `01 q[0..31]` | load block, set mask | same | same | `01` |
| `02` | S: write words | 0xEFEF or 0x8EF1–0x8FEF ignored; else program n = p[3]/2 words at addr+1 (`FUN_0800862c`) | same exclusions; addr+1 = 0 → **erase** first (`FUN_08015478`); ≤ 0x2000 → page program (`FUN_08015e78`), else config write (`FUN_0801666c`) | 0xEFEF ignored; else `FUN_0800993a` | `01` ok / `00` busy-poll timeout (drv 3); drv 5/6 always `01` |
| `03` | S: read | addr 0xEFF0 → ID word (0x2014 if width 16, else 0x200B), r[1] = 0; p[3] = 1 → one word without increment; else p[3]/2 words | 0xEFF0 → ID at 0x4014 (q[26] = 1) / 0x4020; else n words (`FUN_08015d88`) | 0xEFF0 → `00 00`; else `FUN_080098e0` | words LE from r[0] |
| `04` | — | read check word 0x8005 (16-bit) / 0x1005; flag = equals 0x9555 / 0x1555 | 0x10005 vs 0x5555 | 0xE005 vs 0x5555 | r[0] = 0x20000A83, r[1] = flag |
| `05` | `05 vL vH` | **4-slot record**: slots 0x8001–4 (16-bit) / 0x1001–4, flag 0x8000 / 0x2000; stop if a used slot holds v; else program `flag|v` into the first free slot | slots 0x10001–4, flag 0x2000, 13-bit v | slots 0xE001–4, flag 0x4000, 14-bit v | `00` (< 4 used) / `03` (all used) |
| `06` | `06 vL vH x x sub` | sub = 2: `03` + 4 stale bytes; else program 0 into every slot matching v | same | same | `00` |
| `07` | — | wire 0x50 / 0x01 + 4 | slow 0x1B + 4 | slow 0x0C + 4 | `01` |
| `08` | — | 0x53 / 0x02 + 4 | 0x1D + 4 | 0x0E + 4 | `01` |
| `09` | — | 0x11 / 0x0B + 4 | 0x1E + 4 | 0x0F + 4 | `01` |
| `0B` | — | — | — | 0x0F + 4 | `01` |
| `12` | L: NOR write | erases §4, then write p[4] bytes | same | same | `01` |
| `13` | L: NOR read | p[4] bytes | same | same | raw from r[0] |
| `14` | `14 aL aH n` | stores to 0x200007B8 / 0x200009A8 (unused) | same | same | `01` |
| `15` | same | same | same | same | stale report |
| `16` | L: read | p[4]/2 words (`FUN_08017dac`) | `FUN_08015d88` | `FUN_0801302e` (offline opcodes) | words from r[0] |
| `18` | `18 x sL sH n x x go off` | PB10 low / PA6 high / PA7 in; entry `FUN_08017108(off = p[8], seed = p[2..3], 0, go = p[7])` (§6.2); PB10 floating | entry `FUN_08015134(vsel, key, q[26], 0)` | entry `FUN_08009064` | `01` (drv 3); `01`/`00` (drv 5/6) |
| `19` | L: write | program p[4]/2 words at addr (no +1), then **VPP off**, 7 ms | same (driver 3's routine) | nothing | `03` ok / `00` fail; drv 6 `03` |
| `20` | `20 sL sH … off` (p[8]) | flag 0x200008F5 = 1; `FUN_08017108(p[8], p[1..2], 0, 1)`; green LED | `FUN_08015134(…, 1)`; green | VDD-only entry `FUN_08012fcc`; green | `01` (drv 3); `01`/`00` |
| `21` | — | VPP off, VDD off | slow 0x02, VPP off, VDD off | VDD off | `01` |
| `22` | — | `FUN_0802571c(q[0])`, 5 ms | VDD 3.3 V if 0x20000A9D = 0 else 5 V | VDD 5 V | `01` |
| `26` | `26 aL aH x n` | read n **data-EEPROM bytes** via instruction execution (`FUN_0800850c`) | n/2 words at addr + 0x2000 | same (`FUN_080098e0`) | bytes / words from r[0] |
| `27` | S: write | write p[3] EEPROM bytes at addr+1 (`FUN_08008584`) | program p[3]/2 words at addr+1 | `FUN_0800993a` | drv 3 `00` ok / `01` error; drv 5 `00`; drv 6 `01` |
| `35` | — | 200 ms, `NVIC_SystemReset` | same | same | none |
| `42` | — | start the standalone cycle (slot 2) | same | same | `00`, later the cycle's report |
| `43` | S | `FUN_08008798`: EXECUTE q[25], 6 × (0x04F0, 0x1989), (0x04CD, 0x1982), each + 4 clocks + 10 µs, then data 0x3FFF | — | — | `01` |
| `70` | `70 f` | bit 3 → red else green; f & 3: 1 = 3.3 V, 2 = 5 V, else off; **f = 0x0A = LED only** | same, no 0x0A exception | same | `01` |
| `72` / `74` | — | — | — | — | `03` |
| `90` | — | **chip entry** (§6.2) | copy of driver 3's code | `FUN_08009064` (result ignored) | `22` |
| `EE` | — | ID word 0x2014 / 0x200B | ID at 0x4014/0x4020, r[1] = 0 | r[0] = low byte of 0x200B | word / byte |
| `EF` | — | VPP off | VPP off | VPP off | `01` |

## 6. Wire sequences

`C(x)` command frame, `D(x)` data frame, `R(c)` read frame with command c, `+t` delay.

### 6.1 Driver 1 **[obs]**

Entry (`FUN_080141b0`/`FUN_080140d8`, mode q[3]):
- q[3] = 0 or 2: VDD 5 V, 5 ms, VPP on, 3 ms (+28 ms if chip byte 0x20007A80 = 0xF7); if q[24] ≠ 0: `C(q[24]) D(0x2AD5)`.
- q[3] = 1 or other: VPP on, 5 ms, VDD 5 V, 3 ms, `C(q[24])`.
- q[3] = 3: VDD via the pot-0x5A path (`FUN_08025504`), VPP, 5 ms, `C(q[24])`.
- Width 14 with chip-byte high nibble ≠ 0xF always uses VPP first.

| Primitive | Sequence |
|---|---|
| read word (`FUN_080192c4`) | `C(q[16]) D(addr)` then `R(q[20])` |
| program word (`FUN_08019a48`) | blank words (== mask) are only verified; else up to 3 tries: `C(q[16]) D(addr) C(q[17]) D(w) C(q[22])`, wait try × (q[2]+1) × 5 µs, `C(q[23])`, `R(q[19])` and compare; after 3 failures the boost pattern (q[14]/q[15]) and 3 more tries |
| exit | VPP off (+10 ms), 10 ms, VDD off (+50 ms), 30 ms |

### 6.2 Driver 3 **[obs]**

**Entry `90`** (0x08017AFE):
```
VPP on (level q[0], incl. 5 ms) +20 ms;  VDD 5 V +300 ms
if q[24] != 0:  C(q[24]) D(0x2AD5)
+40 ms;  C(0x05) +10 µs  C(0x0A) +10 µs  C(0x3A) +10 µs  D(0x74A0) +10 ms  C(0x0A)
reply 22
```
(5-bit commands send 0x3A as 0x1A; 15-bit data keeps 15 bits of 0x74A0.)

**Entry `18`/`20` = `FUN_08017108(off, seed, p5, go)`**:
```
VPP off, 5 ms, VDD off, 5 ms                         (≈ 70 ms with built-in delays)
if off != 0: stop (power-down only)
width 16:  VDD 5 V +5 ms, VPP on +1 ms                (VDD first)
           if go: C(q[24]) D(0x2AD5) +10 ms C(0x05) +10 µs C(0x0A) +10 µs C(0x3A) +5 µs
                  D(p5 & 8 ? 0x74A0 : key(seed))
width 14:  VPP on +5 ms, VDD 5 V +5 ms                (VPP first)
           if go: C(0x0D) +10 ms; for cmd 18 (not 20): slow C(0x0A)
```
```
k   = ((s & 0x0007) << 10) | ((s & 0x01C0) << 1) | ((s & 0x0038) << 1)
    | ((s & 0x1000) >> 9)  | ((s & 0x0E00) >> 9)
key = k ^ 0x1B65                                       (also stored at 0x20000A98)
```
The standalone cycle enters with `key(seed)` to program and with 0x74A0 to verify → **0x74A0 = read/verify entry,
seeded key = program entry** **[inf]**. Seed = NOR 0x5800 (host-supplied) or `18` p[2..3].

**16-bit pre-check** (`FUN_08009f88`, standalone only): VPP off, VDD off, VDD 5 V +6 ms, VPP level 2 +15 ms,
`[C(q[24]) D(0x2AD5)]` +10 ms, `C(5) C(0x0A) C(0x3A) D(0x74A0)` +10 ms, `C(0x0A)`, six instruction words
(0, 0, 0x0408, 0x76F1, 0, 0) via `FUN_080123a8`, `D(0)` + 4 clocks + `D(0xFFFF)`, VPP off; then 0x2014 must be ≠ 0
(chip present) and 0x2002 must have high byte 0x40–0x7F and low byte ≥ 0x80 (else error 0x2E).

**Read** (`FUN_08017dac`): `C(q[16]) +10 µs D(addr)`; per word: `+10 µs R(q[19])`, if not last `+10 µs C(q[21])`.

**Program** (`FUN_0800862c`): `C(q[16]) +10 µs D(addr) +10 µs`; per word: `C(q[17]) +10 µs D(w) +10 µs C(q[22])
+10 µs`, busy-poll (§2.3), `+10 µs`, if not last `C(q[21]) +10 µs`. Config words 0x2000 + i (mask 0x20007A76, plus
serial-number words) use one load-address per word (`FUN_08018504`). No verify in the online command.

**4-slot record** (`05`/`06`): `C(q[16]) D(slot) C(q[17]) D(flag|v) C(q[22]) C(q[23])`, 10 µs gaps, no busy poll.
Meaning (bank counter / checksum log for MTP parts) **[inf]**.

**Data EEPROM** (16-bit cores, cmds `26`/`27`): read byte = `C(0x0A)`, 10 words each `D(w)` + 4 clocks:
`0000 0000 0480 76B8 (0400+addr) 66BA 0401 76B8 0000 0000`, `D(0)` + 4 clocks + `D(0xFFFF)`,
`C(0x39) D(0x40B9) R(0x56)` → byte. Write byte = `0000 0000 0484 76B8 (0400+data) 66B9 (0400+addr) 66BA 0402 76B8
0000 0000`, then poll `C(0x39) D(0x40B8) R(0x56)` while bit 1 is set (2000 polls per call), bit 3 = error, 5 ms per
byte. As instructions: `04nn` load literal, `76rr`/`66rr` store to SFR rr, `40rr` load SFR rr; SFR 0xB8 EEPROM control,
0xB9 data, 0xBA address **[inf]**.

### 6.3 Driver 5 (MTP without VPP) **[obs]**

**Entry `FUN_08015134(vsel, ?, keyword, ?, mode = q[26], flag)`**, vsel = 0x20000A9D (from the NOR image, not from
`01`), slow frames with q[10] bits, 10 µs gaps:
```
VDD off (+50 ms) +50 ms
mode 2:   VDD on, SCK high 2 ms, SCK low 10 ms, VDD off (+50) +10 ms, VDD on
          ≤100 × { +4 ms, D25(0xFAC35F) +10 µs, D26(0xFFFFFF) +10 µs, C(0x01) +10 µs, read16 == 0x5555 ? done }
          ok and flag 0: +10 µs C(0x19)
mode 0:   VDD on; online: SCK high 2 ms, SCK low, +50 ms
          (stored image: +300 ms, SCK high, +500 ms, ≤2 × {3 bytes as UART frames on SCK (8N1 LSB first,
           104/52/26 µs per bit), 3 bytes received on PGD, compare}, SCK low)
          VDD off (+50) +10 ms
mode 0/1: VDD on (3.3 V only if vsel = 0 and mode ≠ 1, else 5 V)
          ≤1000 × { +1 ms, C(0x00), D16(0xAC35), +25 µs, C(0x01) +10 µs, read16 == 0x5555 ? done }
          mode 0 flag 0: C(0x19)        mode 0 flag 1: nothing
          mode 1 flag 1: C(0x19) C(0x1A) C(0x14) D(keyword & 0xFFFF) C(0x14) D(keyword >> 16)
          mode 1 flag 0: C(0x19) C(0x1A) C(0x14) D(0x74A0) C(0x14) D(0x6AD5)
```
keyword = 0x20000A8C:0x20000A88 (NOR 0x5800, or driver-3-style `18`).

| Operation | Sequence |
|---|---|
| read (`FUN_08015d88`) | `C(0x04) D(addr)`; per word `C(0x06) read16 C(0x05)`; addresses ≥ 0x10000 send bit 16 (18-bit frame) |
| program 16-word page (`FUN_08015e78`) | `C(0x17) C(0x18) C(0x13) C(0x04) D(0)`; per word `[C(0x05)] C(0x14) D(w) C(0x15) C(0x16)`; `C(0x07) C(0x0E) C(0x04) D(page) C(0x0F) +1500 µs C(0x10) +150 µs C(0x11) C(0x12)` |
| erase (`FUN_08015478(addr)`) | `C(0x07) C(0x08) C(0x04) D(addr) C(0x0F) +2500 µs C(0x10) +150 µs C(0x11) C(0x12)` (addr 0 = code, 0x2000 = data) |
| config word (`FUN_0801666c`) | erase step with `C(0x0A)` on row 0x4000 and 2500 µs, then the program step with `D(word)`, `C(0x0E)`, **3500 µs**; config row read twice (`FUN_08015d88(0x4000, …, 0x40)`) and compared |

Opcode names from use **[inf]**: 0x04 load address, 0x05 increment, 0x06 read, 0x14 load latch, 0x15/0x16 latch,
0x17/0x18/0x13 prepare, 0x07 + {0x08 erase, 0x0A config erase, 0x0E program}, 0x0F HV on, 0x10 HV off, 0x11/0x12 finish.

### 6.4 Driver 6 **[obs]**

| Operation | Sequence |
|---|---|
| entry `90`/`18` (`FUN_08009064`) | VPP off (+10), VDD off (+50), 10 ms; VPP level 3 (≈ 5.5 V) +50 ms; VDD 5 V +100 ms; ≤1000 × {+1 ms, C(0x00), D16(0xAC35), +25 µs, C(0x01) +10 µs, read16 == 0x5555 ? done}; ok: +10 µs C(0x0A) |
| VDD-only entry `20` (`FUN_08012fcc`) | VDD off (+50) +10 ms, VDD 5 V; ≤100 × {C6(0x00) +10 µs D16(0xAC35) +200 µs C6(0x1E) +10 µs read16 (no extra clocks) == 0x1555 ? done, +1 ms} |
| online read | `C(0x02) D(addr) C(0x05) read16`, next words `C(0x03) C(0x05) read16` (no delays) |
| online program (`FUN_0800993a`) | `C(0x02) D(addr) C(0x04) D(w) C(0x06) C(0x07)`, next words `C(0x03) C(0x04) D(w) C(0x06) C(0x07)` (no delays: the chip times itself **[inf]**) |
| offline read word (`FUN_08013054`) | `C6(0x03) +10 µs D(addr) +10 µs C6(0x1B) +10 µs read16` |
| offline program word (`FUN_080137f4`) | `C6(0x03) D(addr) C6(0x14) D(w) C6(0x17) +100 µs C6(0x18)` |

## 7. Standalone cycle (button or `42`) and calibration

| Driver | Routine | Flow **[obs]** |
|---|---|---|
| 1 | `FUN_08013940` | entry → program from NOR in 512-word blocks (`FUN_08018838`) → verify (`FUN_08019894`) → option/calibration words → pass counter in NOR; report `00` or `00 c3 c2 c1 c0` (calibration result) / `01 code` |
| 3 | `FUN_08016818` | reload + check image (`FUN_08011d00`, `FUN_08017e08`, `FUN_0801730c`), count limit; 16-bit: pre-check; ≤ 3 attempts: entry `key(seed)` → ID (0x2014/0x200B low byte vs 0x20007A83) → calibration (flag bit 6: per slot VDD 5/3.3 V, EXECUTE q[25], run the 26-word set-up program, adjust the trim with the 6-word program while counting the chip clock on PGD, `FUN_0801170c`/`FUN_080225b0`/`FUN_0800c0ec`) → re-enter → code (0x200-word blocks, `FUN_080183c8`) → config (`FUN_08018504`) → EEPROM (flag bit 2) → re-enter with 0x74A0 → verify code (`FUN_08018280`), 0x2002 unchanged (16-bit), config (`FUN_08017210`), EEPROM; VPP off, VDD off, 200 ms; report `00` (+ 8 serial bytes) / `01 code` |
| 5 | `FUN_08014584` | entry → config row read twice → ID (0x4014/0x4020) → mode 1: 0x4008/0x4009 must equal the key words (error 0x14) → erase (0x2000 if EEPROM, then 0) → pages → config (`FUN_08012e70`) → EEPROM → config verify (`FUN_08016570`, one rewrite `FUN_08013110`) → code verify (`FUN_0801648c`); ≤ 5 attempts; mode 2 ends with `C(0x14) D(0xA5A5) C(0x02)` |
| 6 | `FUN_08008d04` | VDD-only entry → `C6(0x0A)` → read 0x2001; if its low 7 bits are all 1 and calibration is on: IRC trim by binary search 0…0x7F (`FUN_08012f1c`, target count 0x26F–0x273), re-enter → **VPP level 3, 5 ms, C6(0x12), VPP level 2 (≈ 8.9 V), 2 ms** → code → config 0x2000, 0x2002, 0x2008, 0x2009, 0x2001 = 0x3F80 | trim → **VPP level 3, C6(0x1D), VPP off, 20 ms** → verify code and config |

Error codes in `01 code` reports **[obs]** codes / **[inf]** meaning:

| Code | Meaning |
|---|---|
| 0x01 | chip absent (driver 1) |
| 0x02 | blank check (driver 1) |
| 0x03 | program (driver 3: program/blank) |
| 0x04 | verify |
| 0x05 | calibration |
| 0x06 | option / config |
| 0x08 | rolling code / serial area not blank |
| 0x0A | EEPROM |
| 0x0C | ID mismatch |
| 0x0F | count limit reached |
| 0x14 | key words mismatch (driver 5 mode 1) |
| 0x2E | factory word 0x2002 out of range (driver 3, 16-bit) |

## 8. Recipe: program a 16-bit C-family MTP chip directly (driver-3 algorithm, e.g. HC18M5830) **[inf]**

Hardware: PGC, PGD (bidirectional, pull-down when reading, level shifter at target VDD), switchable 5 V VDD and an
8.5–8.9 V VPP.
```
param: cmd_bits=8, frame_bits=18, width=16, A=0x59 D=0x5A RD=0x56 INC=0x5C BEG=0x1D END=0x1E ENTRY=0x18
send(v,n):  for i<n: PGD=bit i; PGC=1; ~0.5 µs; PGC=0; ~0.5 µs;   PGD=0
data(v):    send(v | parity16(v)<<16, 18)
read(cmd):  send(cmd,8); 10 µs; PGD input pull-down
            for i<16: PGC=1; ~0.5 µs; PGC=0; bit i = PGD; ~0.5 µs;   2 more clocks; PGD output low
enter_verify():       VPP on; 20 ms; VDD 5 V; 300 ms; send(ENTRY,8); data(0x2AD5); 40 ms
                      send(0x05,8); 10 µs; send(0x0A,8); 10 µs; send(0x3A,8); 10 µs; data(0x74A0); 10 ms; send(0x0A,8)
enter_program(seed):  VDD 5 V; 5 ms; VPP on; 1 ms; send(ENTRY,8); data(0x2AD5); 10 ms
                      send(0x05,8); send(0x0A,8); send(0x3A,8) (10 µs gaps); data(key(seed))
read n words at a:    send(A,8); data(a); each: read(RD); send(INC,8)
program:              send(A,8); data(a); each: send(D,8); data(w); send(BEG,8)
                      clock until PGD rose and fell (≤27000 clocks); send(INC,8)
exit:                 VPP off; 10 ms; VDD off
```
For OTP parts use the driver-1 algorithm (§6.1) with the part's `.cif` block (frames from q[8..13], opcodes from
q[16..24], timed program pulses instead of the busy poll). The seed and calibration data come from the host; whether
programming also works after the 0x74A0 entry is unknown **[?]**.

## Evidence
- Choice → driver: host 0x48ce20 (`[SpecialChips]` bytes burner+0x22828 / +0x219c8), RTTI ctors 0x4601c0, 0x43a180.
- Pull-down on reads: `FUN_080198fc`, `FUN_080182e8`, `FUN_08015cd0` all clear ODR bit 8 (BRR 0x100) after setting
  CRH nibble 8.
- Driver 1 `70` LED: bit set → `FUN_08010f10(1)` = PA10 (red).
- NOR erase lists: `FUN_08019d40` / `FUN_0801741c` / `FUN_08015548` / `FUN_08009290` case 0x12 (`FUN_08009d34(n)`
  4 KB sector at (n−1)·0x1000, `FUN_08009d16(n)` 32 KB block at (n−1)·0x8000, `FUN_08009cf8(n)` 64 KB block).
- Reboot `35`: 200 ms (`FUN_08008a54(200)`), DSB, AIRCR = 0x05FA0004 at 0x080098a0, 0x08015c8c, 0x08017b96, 0x0801a0be.
