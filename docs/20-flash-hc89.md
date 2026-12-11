# HC-LINK V5 — driver 0: HC88 / HC89 (8051 "FLASH" series), two-wire and JTAG

Tags: **[obs]** read from firmware code/data or captures · **[inf]** inferred · **[?]** unknown.
Function names are Ghidra `FUN_<addr>` in the application (`LINK V1.0.0.14`, base 0x08005000). "p[n]" = byte n of
the 64-byte OUT report (copied to RAM 0x200053CC), "r[n]" = byte n of the IN report (built at 0x2000540C).
Host-side view (which bytes HC-Programmer puts where, and why): [10-host-protocol.md](10-host-protocol.md) §4.
Pins and voltages: [01-hardware.md](01-hardware.md). Offline image store: [50-common.md](50-common.md) §5.

## 1. Selection and framing

- Selected by `Choice` + `00` (also the power-on default unless NOR byte 0x7FFFF says otherwise) **[obs]**.
  HC-Programmer uses it for every part of its FLASH series (HC88/HC89/HC8x/SQ8F) **[obs]** (host 0x48ce20).
- Handler `FUN_08020e24`, called as `slot3(p[1], p)`; it ignores the argument and **switches on p[0]** **[obs]**.
- Two transports ("sub-modes", RAM 0x20000818), chosen by command `30 m`:
  **m = 1 two-wire** (Holychip calls it "SWD"; HC-Programmer sends `30 01`), **m = 0 four-wire JTAG-style**
  (`30 00`, RAM default after power-up) **[obs]**. Both expose the same host command set (§3).
- Reply = one 64-byte IN report. **r[0] = status: `03` OK, `04` failed, `05` connect timeout / ID mismatch,
  `06` unlock or halt failed**; data from r[1]. Unused reply bytes are stale (buffer never cleared) **[obs]**.
- Unknown command: **no reply at all in sub-mode 1**, `04` in sub-mode 0 **[obs]**.

Addresses: 16-bit LE `a16 = p[1] | p[2]<<8` for target memory; 24-bit LE `p[1..3]` for the HC-LINK's NOR.

## 2. Status and timing parameters (`71`)

`71 dL dH tPOR x nL nH rst e f g` **[obs]** (`FUN_0800beb4`; RAM defaults before any `71`: d = 8, t = 0xE8,
N = 10, from 0x20000810…):

| Byte | Name (HC-Programmer INI key) | Meaning |
|---|---|---|
| p[1..2] | `JTAGTckTime` | clock delay *d* for every half clock (only the low byte is used by the loop) |
| p[3] | `PORTime` (low byte) | connect timeout in **10 ms ticks** (TIM4) |
| p[4] | `PORTime` high byte | unused |
| p[5..6] | `DACKMaxCount` | *N* = max. STATUS polls per injected instruction / programmed byte |
| p[7] | reset pin config | bit 7 = 0: PB2 (nRESET) input = released; bit 7 = 1: PB2 output, level = bit 6 |
| p[8..10] | host "power/detect" bytes | passed to a stub (`FUN_08006846` returns 0): **ignored by the HC-LINK** **[obs]** |

Captured: `71 07 00 f4 00 e8 03 00 00 0a 31` → d = 7, timeout 0xF4 × 10 ms = 2.44 s, N = 1000, RST released.

## 3. Command table

### 3.1 Commands of both sub-modes **[obs]**

| Cmd | Request | Effect | Reply |
|---|---|---|---|
| `12` | `12 a0 a1 a2 n d[n]` (24-bit LE NOR address, data from p[5]) | NOR write. Address 0x018000 first erases the 64 KB blocks 0x10000, 0x20000, 0x30000, 0x70000 and writes **`00` to NOR 0x7FFFF** (power-on driver = 0); address 0x030000 first erases block 0x30000 | `03` |
| `13` | `13 a0 a1 a2 n` | 2 ms, NOR read of n bytes | **raw data from r[0]** (no status byte) |
| `30` | `30 m` | sub-mode := m | `03` |
| `31` | `31 b0 b1 b2 b3` | UART bridge on, baud = u32 LE; forwarded length = p[63] of each later report | `03` |
| `33` | as `31` | bridge on, forwarded length = whole report | `03` |
| `32` | — | bridge off | `03` |
| `35` | — | USB disconnect (PC10 high) + `NVIC_SystemReset` | none |
| `5A` | — | line reset (two-wire, §4.3) / TAP reset → Run-Test/Idle (JTAG) | `03` |
| `5C` | — | read IDCODE (§4.5 request `81`) | `03` + u32 LE |
| `70` | `70 f` | f bits 1:0: 1 → VDD 3.3 V, 2 → 5 V, 0/3 → off. LED: bit 2 then **bit 3 (wins): 1 → green "OK", 0 → red "FAIL"**. Bit 7: wait 5 ms + ADC (channel 9) | `03`, r[1] = PC8 (SDA) level, r[2..3] = ADC value (0 if bit 7 clear) |
| `71` | §2 | timing / reset pin | `03` / `04` |
| `72`, `76` | — | nothing | `03` |
| `73` | — | 5 ms, ADC, converted (`FUN_0800a0e0`) | `03` + u16 **[inf: VDD measurement]** |
| UART escape | `"2STOP"` at **p[0..4]** | bridge off (only while the bridge is on) | `03` |

Host values seen: `70 03` (off, red), `70 04` (off, red: bit 2 is overridden by bit 3 = 0), `70 08` (off, green),
`70 09` / `70 0A` (VDD 3.3 / 5 V left on, green) **[obs]** values / **[inf]** host intent.

### 3.2 Target commands (sub-mode 1 handler functions; sub-mode 0 equivalents in §8)

Notation: **S1** = p[1],p[2] and **S2** = p[3],p[4] are "SFR writes" executed on the target as `MOV direct,#imm`
(opcode 0x75): **first byte = value, second byte = SFR address**. `86 0D 94 D2 95 …` executes `MOV 94h,#0Dh`,
`MOV 95h,#0D2h` **[obs]**.

| Cmd | Request | Function | Effect / reply |
|---|---|---|---|
| `80` | `80 s x n` | `FUN_0801d4fa` | read n SFR/direct bytes from s (`MOV A,dir`, A saved/restored) → `03` + n bytes |
| `81` | `81 s x n d[n]` | `FUN_0801faa0` | write n SFRs from s (`MOV dir,#val`) → `03` |
| `82` | `82 s x n` | `FUN_0801d490` | read IDATA via R0 (`MOV R0,#a; MOV A,@R0`); A, R0 restored; address 0 returns the saved R0 |
| `83` | `83 s x n d[n]` | `FUN_0801fa34` | write IDATA (`MOV R0,#a; MOV @R0,#v`) |
| `84` | `84 aL aH n` | `FUN_0801d600` | read n XDATA bytes (burst, access mode 5) → `03` + n bytes |
| `85` | `85 aL aH n d[n]` | `FUN_0801fc24` | write XDATA (burst, access mode 3) |
| `86` | `86 S1 S2 aL aH n` | `FUN_0801d254` | **read code** through a 1 KB cache (§6.1) → `03` + n bytes |
| `87` | `86`-layout + `d[n]` from p[8] | `FUN_0801f69c` | **program code**, 1 KB buffered (§6.2) |
| `88` | `88 S1 S2 aL aH` | `FUN_0801c780` | **erase** (one program cycle in the mode set by S1/S2, §6.4) |
| `89` | `89 aL aH m` | `FUN_0801d99c` | access mode := 0, `MOV DPTR,#a`, then access mode := m if m ≠ 0 |
| `8A` | `8A n` | `FUN_0801dc94` | burst read n bytes in the current mode → `03` + data from **r[1]** |
| `8B` | `8B n d[n]` (data from p[2]) | `FUN_0801fda0` | burst write, no status polling (70 µs after byte 0, 5 µs at the end) |
| `8C` | like `87` | `FUN_0801f754` | **fast program**, 128-byte buffer (§6.3); sub-mode 1 only |
| `90` | `90 id[4] pw[8] flags t` | `FUN_0801c544` | **connect** (§5) → `03` + ID / `05` + last ID / `06` + ID |
| `91` | — | `FUN_0801dfe0` | CTRL ← 0x56, wait halted: **step** **[inf]** |
| `92` | — | `FUN_0801d76c` | CTRL ← 0x54, wait, CTRL ← 0x50: **run** **[inf]** |
| `93` | — | `FUN_0801e074` | CTRL ← 0x54, wait: **halt** **[inf]** |
| `94` | `94 k` + k × 10-byte entries | `FUN_0801de6c` | set hardware breakpoints (§4.5) |
| `95` | — | `FUN_0801cbf8` | CTRL ← 0x74, 1 ms, CTRL ← 0x54, wait: **reset + halt** **[inf]** |
| `96` | — | `FUN_0801dc3c` | `03` + STATUS bit 3 (halted) |
| `97` | — | `FUN_0801dd38` | `03` + STATUS bit 10 **[?: breakpoint hit]** |
| `98` | `98 k` + k × `b0 b1 b2` | `FUN_0801d834` | execute k raw instructions; IR = `b2<<16 | b1<<8 | b0`, so **b2 = opcode** (host sends instructions byte-reversed) → `03`/`04` (r[1] stale) |
| `99` | — | `FUN_0801d5c0` | `03` + 16-bit register 0x0F **[inf: PC]** |
| `9A` | `9A aL aH` | `FUN_0801fc10` | execute `LJMP a` (set PC) |
| `9B` | — | `FUN_0801d214` | `03` + A |
| `9C` | — | `FUN_0801f684` | `MOV A,#r0` with an undefined r0 **[?]** |
| `9D` | — | `FUN_0801c4ac` | clear breakpoints 0–3 |

Danger list: `70`/`90` switch target power, `87`/`8C`/`88`/`85`/`8B` change the target, `12` erases the offline
store, `35` reboots.

## 4. Two-wire wire protocol (sub-mode 1)

### 4.1 Pins and line handling **[obs]**
- **SCK = PC5** (P2 TCK), push-pull. **SDA = PC8** (P2 TDO) through the LVC245, **PC9 = buffer direction**
  (0 = MCU → target, 1 = target → MCU).
- Drive: PC9 = 0, then PC8 output push-pull. Release: PC8 ODR = 1, PC9 = 1, PC8 input with **pull-up**.
- Signal levels = HC-LINK VDD; nothing is driven unless VDD is on ([01-hardware.md](01-hardware.md) §4).

### 4.2 Clock and timing
```
clk():   delay(d); SCK = 1; delay(d); SCK = 0          d = cmd 71 p[1]
delay(n): n+1 passes of a ~4-instruction loop          (FUN_08013108)
```
- Host changes SDA after a falling edge; the target samples on the rising edge **[inf]**.
- Host samples SDA right after the previous falling edge, before the next clock → the target drives a bit from a
  rising edge through the following falling edge (ARM-SWD-like edge use) **[inf]**.
- d = 7 measured ≈ **300 kHz SCK**, SDA changing 0.3–0.9 µs after falling edges **[obs]** (logic capture). A clone
  should make the half period configurable; ≈1.5 µs reproduces the stock behaviour.
- **2 µs** wait after releasing SDA, before the turnaround clock (`FUN_08008a98(2)`) **[obs]**.

### 4.3 Line reset (`FUN_0801de40`) **[obs]**
SDA driven high, **65 clocks**; SDA low, **5 clocks**; SDA stays driven low, SCK low. With one failed ID request this
is the 84-clock cycle seen on a dead line (65 + 5 + 11 request + turnaround + 2 ACK).

### 4.4 Frames **[obs]**

**Request** (`FUN_0801fedc(req)`):
```
[if SDA released: SDA = 0 driven, 1 clock]                turnaround
SDA = 1, 1 clock                                          start
8 bits of req, LSB first, 1 clock each
SDA = 0, 1 clock                                          stop
SDA = 1, 1 clock                                          park
release SDA (pull-up), wait 2 µs, 1 clock                 turnaround
ACK: 2 bits, each sampled before its clock, LSB first
```
`ack = b0 | b1<<1`: **1 = OK**; 2 = WAIT/FAULT → the firmware writes `01` to register 0x0C (abort/clear
**[inf]**) and fails; 3 = nobody driving → fail.

**Read data** (`FUN_0801dde0(n)` + `FUN_0801de20`): n bits LSB first (sample, clock), then one parity bit
(sampled and clocked, **not checked**); SDA stays released.

**Write data** (`FUN_0801fe58(v,n)` + `FUN_0801ffa4(p)`): turnaround (SDA = 0 driven, 1 clock), n bits LSB
first, one **even-parity** bit (XOR of the data bits; `0x0801c518` 8-bit, `0x0801c4e8` 16-bit, `0x0801c4fe`
32-bit), then SDA = 0.

**Burst** (request `03` or `82` after register 0x0A was set): per byte 8 data bits + parity, plus **one idle clock
between bytes** (not after the last).

### 4.5 Request codes (register map) **[obs]**

| Two-wire req | JTAG reg (IR 0xB) | Dir / width | Use |
|---|---|---|---|
| `81` | IR 1 (IDCODE) | R 32 | IDCODE, e.g. 0x736A6808 for HC89S003 |
| `90` | IR 6 (+ IR 7) | W 32 | ICP password word 1 (JTAG also sends word 2 via IR 7) |
| `12` | IR 3 / IR 4 | W 32 | fixed key of the offline path: 0xC5A96C85 if RAM 0x2000086C bit 7, else 0xF0F4FF79 (only when not online and `(0x2000080C & 0x60) ≠ 0`) |
| `84` | 0x80 (11 bit) | W 16 | **CTRL** |
| `05` | 0x81 (11 bit) | R 16 | **STATUS**; done/halted = `(st & 0x0A) == 0x08`; 0x0000 and 0x07FF = no target |
| `88` | 0x86 (24) | W 24 | **instruction register**: `op<<16 | b1<<8 | b2` (LSB first, so b2 leaves first) |
| `03` | 0x83 (8) | R 8 | **data out**: A after an instruction, or the burst stream |
| `82` | — (IR 0xA) | W 8 | **data in**: stream byte in burst/program modes |
| `06` | 0x88 (8) | W 8 | **access mode**: 0 off · 2 code program/erase · 3 XDATA write · 4 code read (MOVC) · 5 XDATA read |
| `0A` | — | W 8 | **burst count** `0x80 | (n−1)`, 0 = off (JTAG mode has no count: one 8-bit DR scan per byte) |
| `0C` | — | W 8 | abort/clear, value `01` |
| `0F` | 0x85 (16) | R 16 | cmd `99` value **[inf: PC]** |
| `A0 22 24 A6`, `28 AA AC 2E`, `30 B2 B4 36`, `B8 3A 3C BE` | 0x8C/0x8E/0x90/0x92/0x94 + 10·i | W8, W16, W24, W24 | hardware breakpoints 0–3 (JTAG: 0–7); codes from the RAM table 0x20000834. Fields of `FUN_0801decc(i,a,b,c,d,e)`: W8 = e, W16 = `a<<8|b`, W24 = c, W24 = d **[?]** meaning. Quirk: the 24-bit fields get parity over their low 16 bits only |

CTRL values used **[obs]** (meaning **[inf]**): 0x34 then 0x14 = enter debug/halt (connect); 0x54 = halt; 0x50 =
run (after 0x54); 0x74, 1 ms, 0x54 = reset + halt; 0x56 = single step; **0x57 = execute the instruction register**;
0x17 = execute without waiting (`FUN_0801d93c`).

## 5. Connect (`90`, `FUN_0801c544`) **[obs]**

Request: `90 id0 id1 id2 id3 pw0..pw7 flags t` — id = expected IDCODE (u32 LE), pw = ICP password
(two-wire uses p[5..8] as one u32 LE; JTAG uses p[5..8] and p[9..12]), flags = p[13], t = p[14] (25 ms units).

1. If id = 0x736A6815: return at once without writing a status (reply byte 0 stale) **[obs]** (reason **[?]**).
2. Power / reset:
   - flags bit 7 = 0: if t ≠ 0 → VDD off (includes 50 ms), wait **t × 25 ms**, VDD on with mode flags & 3
     (1 = 3.3 V, 2 = 5 V, 0/3 = stays off). t = 0 → power untouched.
   - flags bit 7 = 1: VDD on (mode 1 = 3.3 V, else 5 V); PB2 (nRESET) = bit 6 for t × 25 ms, then inverted
     (bit 6 = 0 → active-low reset pulse). In sub-mode 0 mode 3 = off.
   - Captured `01 02` = off (50 ms), 50 ms, 3.3 V on.
3. Start TIM4 (10 ms tick).
4. Loop from VDD-on (catches the chip while it boots): line reset → request `81` → read 32 bits + parity. Leave when
   the value equals id **twice in a row**. Ticks > timeout (`71` p[3]) → reply **`05` + the second non-zero value
   seen** (u32 LE; `05 01 00 00 00` = no ACK at all).
5. Stop TIM4. Write `90` ← password (two-wire), or IR 6/IR 7 ← the two password words (JTAG); offline path: fixed
   keys (§4.5; JTAG: IR 3 ← 0xF0F4FF79, IR 4 ← 0, or IR 3 ← 0x55AAFFF7 / IR 4 ← 0xF0F4FF79 for ID 0x736A6806 when the
   stored chip name is "105" and not "…A").
6. CTRL ← 0x34, CTRL ← 0x14, poll STATUS until halted (≤ N). Failure → `06` + ID; success → **`03` + ID**.

Any WAIT/FAULT ACK on the way: `0C` ← `01`.

## 6. Instruction injection and flash algorithms (sub-mode 1)

### 6.1 Injection layer **[obs]**
`exec(ins)` (`FUN_0801d868`): write `88` ← ins (24 bit); write `84` ← 0x0057; poll `05` until `(st & 0x0A) == 8`,
max N polls → error.

| Helper | Instructions |
|---|---|
| read A | request `03` (R8) |
| set A (`FUN_0801f684`) | `74 xx` |
| read direct (`FUN_0801d5a0`) | `E5 dir`, read A |
| read IDATA (`FUN_0801d574`) | `78 a` (`MOV R0,#a`), `E6` (`MOV A,@R0`), read A |
| write SFR / IDATA | `75 dir val` / `78 a`, `76 v` |
| save context (`FUN_0801c328`) | A, DPL (`E5 82`), DPH (`E5 83`) |
| restore context (`FUN_0801d730`) | `90 hh ll` (`MOV DPTR`), `74 A` |

The HC-LINK knows no flash-controller details: the **host supplies S1/S2** (from the chip INI, see
[10-host-protocol.md](10-host-protocol.md) §4.3) and the HC-LINK streams bytes in access mode 2 or 4 **[obs]**.
S2 = `A5 95` (`MOV 95h,#0A5h`, the option area) is special-cased: 128-byte window **[obs]**.
SFR 0x94/0x95 = flash-controller mode/key pair **[inf]**.

| Operation | S1 (SFR 0x94) | S2 (SFR 0x95) | Source |
|---|---|---|---|
| plain code read / program | `00` | `00` | host 0x448df0, 0x449f30 **[obs]** |
| code sector erase | `0D` | `D2` | `[IND_SFRADDR0]`/`[IND_SFRDATA0]` **[obs]** |
| mass erase ("ForAllBlock") | `0C` | `C3` | same **[obs]** |
| option area | `0E` | `A5` | same **[obs]** |
| data/EEPROM | per INI | per INI | **[obs]** |

### 6.2 Read code (`86` → `FUN_0801d31c`) **[obs]**
- First packet of a window (buffer offset 0) fills a RAM cache (0x2000749C): 8 × 128 bytes = **1 KB** from the given
  address (one 128-byte chunk when S2 = `A5 95`). Per chunk: save A/DPTR; `exec(75 S1)`, `exec(75 S2)`,
  `exec(90 addr)`; `0A` ← 0x80|127, `06` ← 4, request `03`, 128 × (8 bits + parity + gap clock); `06` ← 0,
  `exec(75 S1)`, `exec(MOV S2.addr,#00)`; restore.
- Each packet returns n bytes from the cache and advances the offset; the cache is dropped at 1 KB (128) or when
  n ≠ 32. **Later packets' addresses are ignored**: read sequentially in 32-byte steps.

### 6.3 Program (`87` → `FUN_0801f934`; fast `8C` → `FUN_0801f808`) **[obs]**
- Packets append to the buffer; the start address comes from the first packet. Flush at 1 KB (`87`) / 128 bytes
  (`8C`), on a packet with n ≠ 32, or when S2 = `A5 95`. Only the flushing packet returns the real result.
- `87` flush: save context, `exec(75 S1)`, `exec(75 S2)`, `exec(90 start)`, `06` ← 2; per byte: request `82` +
  byte + parity, then poll `05` until done (> N polls → fail). For chip codes p[1] of `90` = 0x16, 0x2A or 0x2B a
  byte needing > 128 polls is "slow"; > 10 slow bytes in a row → fail. Then `06` ← 0, re-apply S1, clear S2,
  restore.
- `8C` flush: `exec(75 94 05)`, `exec(75 95 01)`, S1, S2, DPTR, `06` ← 2; `0A` ← 0x80|(n−1), request `82`, n bytes
  back to back with gap clocks, **no status polling** (70 µs after the first byte, 5 µs at the end); `0A` ← 0,
  `exec(75 94 05)`, `exec(75 95 00)`, S1, clear S2, restore. HC-Programmer uses `8C` only after its `98 04`
  preamble on HC89F105A*/3421B/3531B/0322/0332-type parts **[obs]** (host 0x449f30).

### 6.4 Erase (`88`, `FUN_0801c780`) **[obs]**
`exec(90 addr)`, `exec(75 S1)`, `exec(75 S2)`, `06` ← 2, one programmed byte `00` with status polling, `06` ← 0,
re-apply S1, clear S2. Sector vs mass erase is chosen by S1/S2 (§6.1).

### 6.5 Verify
None in the firmware: the host reads back with `86` and compares **[obs]**.

### 6.6 Limits **[obs]**

| Limit | Value |
|---|---|
| connect | `71` p[3] × 10 ms (captured 2.44 s) |
| STATUS polls per instruction / byte | `71` p[5..6] (captured 1000, default 10) |
| slow-byte rule | > 128 polls = slow; > 10 slow in a row → fail (chip codes 0x16/0x2A/0x2B) |

## 7. JTAG sub-mode (`30 00`) — summary **[obs]**

- Pins: **TCK = PC5, TMS = PB1, TDI = PB0, TDO = PC8** (input; connect sets PC9 = 1 and **PA6 = 0**).
- One bit: set TMS/TDI, delay(d), sample TDO, (last bit: TMS = 1, delay(d)), TCK = 1, delay(d), TCK = 0. TDO is
  sampled while TCK is low. Same delay loop and `71` d as two-wire.
- Scans: `FUN_0800e93c` TAP reset → Run-Test/Idle (TMS 1×5, 0); `FUN_0800cfec(v,n)` DR scan (TMS 1,0,0, n bits, 1, 0);
  `FUN_0800d840(v,n)` IR scan (TMS 1,1,0,0, n bits, 1, 0), **IR length 4**; current IR cached at 0x20000822.
- Instructions: IR 1 IDCODE, IR 6/IR 7 host key words, IR 3/IR 4 fixed offline keys, IR 0xA memory stream (8-bit DR per
  byte), IR 0xB debug register access (8-bit DR address, then data DR; register map §4.5).
- `exec(ins)` = `FUN_0800e4c4`: reg 0x86 ← ins, reg 0x80 ← 0x57, poll reg 0x81. Bursts: IR 0xA, one 8-bit scan per
  byte; in code-program mode each byte is followed by a STATUS poll (`FUN_0800fd64`).

Commands only in sub-mode 0:

| Cmd | Request | Reply |
|---|---|---|
| `45`, `60` | — | `03` |
| `5B` | — | TMS high 5 clocks → `03` |
| `5D` | `5D n v0 v1 v2 v3` | raw IR scan of n bits → `03` + 4 captured bytes |
| `5E` | `5E n v0 v1 v2 v3` | raw DR scan → `03` + 4 bytes |
| `5F` | `5F k` + k × `L v0 v1 v2 v3` | k raw scans (L bit 7 = IR, else DR; L & 0x7F bits) → `03` + 4 bytes each |
| `74` | — | `03` + 8 bytes from flash 0x08008008 (code bytes in this build), length 9 |
| `8C` | — | `04` (not supported) |

Sub-mode 0 routines per shared command: `80` 0x0800e2a2, `81` `FUN_0800fd36`, `82` 0x0800e238, `83` `FUN_0800fcca`,
`84` `FUN_0800e398`, `85` `FUN_0800fe1c`, `86` `FUN_0800e0bc`, `87` `FUN_0800fb7c`, `88` `FUN_0800d280`, `89`
`FUN_0800e570`, `8A` `FUN_0800e780`, `8B` `FUN_0800fea0`, `90` `FUN_0800cdf4`, `91` `FUN_0800ea80`, `92`
`FUN_0800e420`, `93` `FUN_0800eae0`, `94` `FUN_0800e978`, `95` `FUN_0800d54c`, `96` `FUN_0800e734`, `97`
`FUN_0800e7a0`, `98` `FUN_0800e490`, `99` `FUN_0800e368`, `9A` `FUN_0800fe08`, `9B` `FUN_0800e08c`, `9C`
`FUN_0800fb64`, `9D` `FUN_0800cdc0`, `5C` `FUN_0800e2dc`.

## 8. Recipes

### 8.1 Emulating driver 0 towards HC-Programmer
Implement §3.1 (`30`, `71`, `70`, `5A`, `35`, `12`/`13` for offline images), §3.2 `90`, `86`, `87`, `88`, `81`,
`98` (and `89`/`8A`/`84`/`8C` for SN/ID and fast-program parts), with replies exactly as tabled. Then map each to the
wire protocol (§4–§6) on your own pins. Keep the status codes `03/04/05/06` and the "no reply for unknown commands"
behaviour of sub-mode 1.

### 8.2 Programming an HC89 directly (two-wire)
```
clk():          wait(T); SCK=1; wait(T); SCK=0                    # T ≈ 1.5 µs
line_reset():   drive SDA=1; 65×clk(); SDA=0; 5×clk()
request(r):     if released: SDA=0 driven; clk()
                SDA=1; clk(); for i in 0..7: SDA=(r>>i)&1; clk()
                SDA=0; clk(); SDA=1; clk()
                release SDA (pull-up); wait 2 µs; clk()
                a0=SDA; clk(); a1=SDA; clk()
                if (a0|a1<<1) == 2: write(0x0C, 1, 8)
                return (a0|a1<<1) == 1
read(n):        v=0; for i<n: v|=SDA<<i; clk();   clk() (parity, ignored); return v
write(r,v,n):   request(r); SDA=0 driven; clk(); n bits LSB first; SDA=even_parity(v); clk(); SDA=0
exec(ins):      write(0x88, ins, 24); write(0x84, 0x57, 16); repeat read16(0x05) until st&0x0A == 8
connect(id,pw): VDD off; wait; VDD on
                loop { line_reset(); x = request(0x81) ? read(32) : 1 } until x == id twice (timeout)
                write(0x90, pw, 32); write(0x84, 0x34, 16); write(0x84, 0x14, 16); wait halted
read_code(a,n): save A,DPL,DPH; exec(75 S1); exec(75 S2); exec(90 a)
                write(0x0A, 0x80|(n-1), 8); write(0x06, 4, 8)
                request(0x03); n × {read(8); clk() between bytes}
                write(0x06, 0, 8); exec(75 S1); exec(MOV S2.addr,#0); restore
program(a,buf): save; exec(75 S1); exec(75 S2); exec(90 a); write(0x06, 2, 8)
                for b in buf: write(0x82, b, 8); repeat read16(0x05) until done
                write(0x06, 0, 8); exec(75 S1); exec(MOV S2.addr,#0); restore
erase(a):       exec(90 a); exec(75 S1); exec(75 S2); write(0x06,2,8); write(0x82,0,8); poll; write(0x06,0,8); …
```
`read16(0x05)` = `request(0x05)` + `read(16)`. ID, password and S1/S2 per part come from the decrypted chip INI
([10-host-protocol.md](10-host-protocol.md) §10.4): `[JTAGForCHIP_ID]`, `[FLASH_SC]`, `[IND_SFRADDR0]`/`[IND_SFRDATA0]`.

## Evidence
- Driver selection: capture `Choice 00` (session2:6) and every reply matching `FUN_08020e24` code paths.
- `70` LED polarity: `FUN_08020e24` 0x70 case: bit 2 / bit 3 set → `FUN_08010f10(2)` (PA9 green), clear → `(1)` (PA10
  red); driver 1 uses the opposite polarity ([30-otp-mtp.md](30-otp-mtp.md) §5).
- `12` erase list: `FUN_08009cf8(2,3,4,8)` = SPI 0xD8 at (n−1)·0x10000, then `FUN_0801bfa0(&0, 0x7FFFF, 1)`.
- `35`: `bl 0x8029440(0)` (USB off, PC10 high), FAULTMASK, AIRCR = 0x05FA0004 at 0x08021c52–0x08021c70.
- `71` field mapping: host `71 A B C D E F G` (0x4b1da0) against `FUN_0800beb4`.
- Ghidra drops tail calls in the bit-bang routines (`FUN_0801de40`, `FUN_08023104`, parity helpers); all wire
  statements were checked against `re/hclink_app.dis`.
