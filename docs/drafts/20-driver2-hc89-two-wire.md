> Superseded by docs/20-flash-hc89.md and docs/21-arm-hc32.md; kept as evidence trail.

# HC-LINK V5 (LINK V1.0.0.14): driver 2 and the HC89 two-wire protocol

Static analysis of the decompiled application (`re/link_app_pseudo`, `re/hclink_app.dis`), the RAM dump
(`re/hclink_ram.bin`) and the existing USB captures (`re/captures/session*.jsonl`). No hardware or USB access, no REA.
Tags: **[obs]** read directly from code, data or captures · **[inf]** inferred · **[?]** unknown.
Function names are Ghidra's `FUN_<addr>` (image base 0x08005000). Helper scripts: `tools/re/usb_seq.py` (capture
dump), `callgraph.py`, `calltree.py`, `argscan.py` (immediate arguments at call sites), `reach.py` (which driver
handler reaches a function).

> **Ghidra caveat [obs].** Ghidra loses tail calls and fall-through entries in the small bit-bang routines. For
> example it shows `FUN_0801de40` without its first call to `FUN_0801e234`, it reverses the delay/edge order in
> `FUN_08023104`, and it merges the three parity helpers at 0x0801c4e8/0x0801c4fe/0x0801c518. Every wire-level
> statement below was checked against the disassembly.

---

## 0. Corrections to earlier notes (read first)

1. **The HC89 session does not use driver 2.** HC-Programmer sends `Choice` followed by byte **0x00** (raw capture:
   `43686f696365 00…`), so `FUN_08007200(0)` selects **driver 0** (table 0x20000754, handler `FUN_08020e24`)
   **[obs]**. Every packet in that session (`30 01`, `71 …`, `90 …`, `70 03`, `70 04`) is a driver-0 command, and
   all the replies match driver-0 code exactly (§2.1, §2.6) **[obs]**.
2. **Driver 2 is the ARM-series (HC32Fxxx, SWD) flash-algorithm engine** plus NOR-store, UART-bridge and power
   commands. Evidence: its commands run DAPLink flash-algorithm calls (`FUN_080284d0` = algorithm syscall,
   `FUN_080290a8` = program, `FUN_08028fe4` = EraseSector, `FUN_08028fac` = EraseChip, `FUN_080288c0` = target
   memory read with 1 KB TAR wrapping), and its 0xED erases 0x1FFFF000–0x1FFFF6FF, which is the option/info area of
   HC-Programmer's ARM parts (`DEV/ARM/HC32F030BC8.ini`: `[ROOL] Address = 0x1FFFF880`) **[obs]/[inf]**.
   HC-Programmer's `DEV/Mcu.ini` lists the series as FLASH = 0, OTP = 1, ARM = 2, MTP = 3, RISC-V = 4. This matches
   `Choice 0` = FLASH (HC89/HC88) and `Choice 2` = ARM **[inf]** (driver numbers ≠ series numbers for the others is
   possible).
3. **The command byte depends on the driver.** The USB handler `FUN_080234e0` copies the 64-byte report to
   0x200053CC and calls `driver->slot3(packet[1], packet)` (0x0802388c: `ldrb r0,[r0,#1]`) **[obs]**.
   - Driver 0 ignores r0 and switches on **packet[0]** (reads 0x200053CC itself) **[obs]**.
   - Driver 2's slot 3 (`0x08005e5c`) passes r0 straight through. So `FUN_08006050` switches on **packet[1]**, and
     its arguments sit at packet[2..] (power value at [3], 32-bit address big-endian at [3..6]) **[obs]**.
     Packet[0] is not looked at by driver 2 **[obs]**. What a host puts there is unknown **[?]**.
4. **FUN_08009b78, FUN_08013600, FUN_08015cd0, FUN_080182e8, FUN_080198fc, FUN_08019720 and FUN_08008810 are not
   part of the HC89 two-wire path.** Reachability from the driver handlers (`tools/re/reach.py`) **[obs]**:

   | Routine | Reached from | Role (from code) |
   |---|---|---|
   | `FUN_08019720(x)` | drivers 1, 3, 5, 6 | write `DAT_200083a2` bits of x on PC8, LSB first. Note: the bit mask is `(m & 0x7f) << 1`, so bits ≥ 8 are always sent as 0. One clock = SCK high, 1 µs, SCK low, 1 µs |
   | `FUN_08009b78` | driver 5 slot 2 (`0x080130f8` → `FUN_08014584`) | entry pattern: 30 clocks with SDA low, 30 clocks with SDA high, then 16-bit reads |
   | `FUN_080198fc` | driver 1 | 16-bit or `DAT_200083a1`-bit LSB-first read |
   | `FUN_080182e8` | driver 3 | same kind of read |
   | `FUN_08015cd0` | drivers 5, 6 | same kind of read |
   | `FUN_08013600` | driver 6 | same kind of read |
   | `FUN_08008810` | driver 5 | clockless (asynchronous) receive on SDA with timeouts |

   These belong to the OTP/MTP families (drivers 1/3/5/6, VPP-based). The HC89 two-wire core is a different set of
   routines: `FUN_08023104`, `FUN_0801fedc`, `FUN_0801fe58`, `FUN_0801ffa4`, `FUN_0801dd90`, `FUN_0801dde0`,
   `FUN_0801de20`, `FUN_0801e234` and `FUN_0801de40` (§3) **[obs]**.

---

## 1. Driver 2 (`Choice\x02`): USB command table

**Packet layout [obs]:** `[0]` ignored · `[1]` command · `[2]` sub-argument · `[3..6]` 32-bit address, **big
endian** (`[3]` = MSB) · `[7]` length or mode · `[8..]` data. Replies are 64-byte IN reports (`FUN_08025280(0x81,…)`).
`FUN_0801b914(s)` sends a status-only reply: `24` (`$`) = OK with the OK LED on, `42` (`B`) = error with the FAIL LED
on (`FUN_08010f10(2)` / `(1)`: PA9 / PA10 **[inf]** LED pins) **[obs]**.

**Pre-dispatch [obs]:**
- *UART bridge active* (`DAT_200006ec` ≠ 0): any packet whose bytes [1..5] are not `"2STOP"` goes out on USART3
  (`FUN_080203f4(pkt, len = pkt[63])`). It is sent whole, starting at byte 0.
- *1 KB streaming active* (`DAT_200009e0` = 1 or 2, set by `F6`/`ED`): the packet is raw data. 64 bytes are appended
  to a buffer at 0x200035CC and `24` is replied. After 16 packets (1024 bytes): mode 1 writes the buffer to the
  **NOR** at the latched address (`FUN_0801bfa0`) and replies `24`. Mode 2 programs it into the **target flash**
  through the flash algorithm (`FUN_080290a8`) and replies `24` or `42`. The mode then ends: the address is **not**
  incremented, so send one `F6`/`ED` per 1 KB block.

| Cmd (pkt[1]) | Request | Effect | Reply |
|---|---|---|---|
| `00` | — | `DAT_200009e2++` (counter) | `24` |
| `31` | `[2..5]` = baud rate (u32 LE, unaligned read) | UART bridge on: PC9 = 1 (buffer target→MCU), PC8 = input pull (GPIOC_CRH nibble 0 = 8), USART3 (PB10/PB11) init, `DAT_200006ec` = 1 | `24` |
| `32` | — | bridge off: PC9 = 0, PC8 = output push-pull 50 MHz | `24` |
| `70` | `[2]` = 1 → VDD 3.3 V (`FUN_080253fc`), anything else → VDD off (`FUN_080256d8`) | target power | `24` |
| `E3` | — | nothing | none |
| `E4`, `EF` | — | ping | `24` + rest of the request echoed |
| `E5` | — | — | 12 bytes STM32 UID (0x1FFFF7E8…F3) |
| `E6` | `[3]` → `DAT_200009e1`; `[4..19]` → 16 bytes at 0x20008448 | key setup: bytes 1..7 −= 0x55, bytes 8..15 += 0x56, byte 0 unchanged | **two** reports: `24`, then the 12-byte UID |
| `E7` | `[3]` = n | n = 0 or 4: VDD off, SCK (PC5) and SDA (PC8) low. n = 1 or 2: call `(*(0x2000004C)+8)()` (pointer set to the table 0x20000A04 by the offline-image loader). n = 3: lines low, VDD off, `FUN_0800a926(25)`, VDD back to the stored mode | `24` |
| `E8` | — | IRQs off, DSB, endless loop → reset by the watchdog **[inf]**. No update flag is written, unlike ASCII `Update` **[obs]**, so it is a plain reboot **[inf]** | none |
| `E9` | — | — | the request echoed |
| `EA` | — | flash-algorithm uninit: `target_set_state(2)`, `(7)` (`thunk_FUN_080289cc`), `DAT_20000064` = 0 | `24` |
| `EB` | `[3]` family, `[4]` variant, `[5]` c, `[6]` d | choose the flash-algorithm table: family 0 → 0x2000016C, 1/2 → 0x20000184, 4 → 0x20000190, 5 → 0x20000178, 6 → 0x2000019C. Variant 0..2 picks entry 0..2 → `_DAT_20000068` (the algorithm descriptor). `DAT_200009ef` = c + 2, `DAT_200009d8` = d | `24` |
| `EC` | `[3]` = 0 → 3.3 V, 1 → 5 V, 2 → off, other → 3.3 V (`FUN_08007078`; stored in `DAT_200009ed`) | target power | `24` |
| `ED` | `[7]` = 0 | start streaming mode 2 (target flash) at the previously latched address | `24` |
| `ED` | `[7]` = 1, `[3..6]` address | program the 1 KB buffer at 0x200035CC into the target at that address | `24` |
| `ED` | `[7]` ≥ 2 | EraseSector at 0x1FFFF000, …100, …, …600 (option/info area of the ARM parts) | `24` |
| `EE`, `F0`–`F3`, `F5`, `FB` | — | ignored | none |
| `F4` | `[3..6]` address | read 64 bytes from the **NOR** (`FUN_0801bce8`), LED on while busy | 64 raw bytes |
| `F6` | `[3..6]` address, `[7]` mode (1 = NOR, 2 = target flash) | latch address and start 1 KB streaming | `24` |
| `F7` | `[3..6]` address | read 64 bytes of **target** memory over SWD (`FUN_080288c0`) | 64 raw bytes, or `42` |
| `F8` | — | flash-algorithm init (`FUN_08029044`): VDD off, 25 ms, VDD to the stored mode, SWD connect (`target_set_state(1)`), download the algorithm, run Init | `24` / `42` |
| `F9` | `[3]` = 1 → LED OK (`FUN_08010fbc(0)`); `[3]` = 0 → LED FAIL plus `FUN_08009b72(0xff)` **[?]** | status indication | `24` |
| `FA` | — | `DAT_200009e2--` | `24` |
| `FC` | `[3..6]` address | algorithm EraseSector(address) | `24` / `42` |
| `FD` | — | algorithm EraseChip, then re-init if `*(algo+0x1c)` | `24` / `42` |
| `FE` | — | **NOR chip erase** (SPI command 0x60, `FUN_0801bd34`), then write one byte `02` at NOR 0x7FFFF | `24` |
| `FF` | `[3..6]` address, `[7]` n, `[8..8+n)` data | program n bytes into the target through the algorithm (`FUN_080290a8`, verifies in 16-byte steps) | `24` / `42` |

Danger list: `E8` reboots, `EC`/`70`/`E7` switch target power, `FE` erases the HC-LINK's own image store, and
`FC`/`FD`/`FF`/`ED` change the target.

---

## 2. HC89 / HC88 ("FLASH series") path: driver 0

### 2.1 Session as captured, decoded **[obs]**

```
GetVersion                          -> "LINK V1.0.0.14"
Choice 00                           -> 03            driver 0 (FUN_08007200(0))
OnLine                              -> 03
30 01                               -> 03            sub-mode := 1 (two-wire); DAT_20000818 = 1
71 07 00 f4 00 e8 03 00 00 0a 31    -> 03            settings (§2.3)
90 08 68 6a 73 | 00×8 | 01 02       -> 05 01 00 00 00   connect, timeout after 0xF4 × 10 ms = 2.44 s
70 03                               -> 03 01 00 00   VDD off; [1] = SDA level (1 = pulled up); [2..3] = 0
70 04                               -> 03 01 00 00   VDD off
OffLine                             -> 03
```
`05 01 00 00 00` means "no matching ID within the timeout". The last non-zero value seen was 1, which is the error
return of `FUN_0801d534` (no ACK), so the chip never answered **[obs]**.

### 2.2 Driver-0 framing **[obs]**

- Command = **packet[0]**. Reply byte 0 = status: **03 OK, 04 failed, 05 connect timeout / ID mismatch, 06 unlock or
  halt failed**. Data follows from reply byte 1 (`DAT_2000540D`). Unknown commands → `04`.
- `30 m` picks the sub-mode (`DAT_20000818`): **m = 0 → 4-wire JTAG-style transport** (IR 4 bits `FUN_0800d840`,
  DR 32 bits `FUN_0800cfec`; command set implemented by `FUN_0800cdf4`, `FUN_0800e*`, `FUN_0800f*`).
  **m = 1 → two-wire transport** (implemented by `FUN_0801c*`–`FUN_0801f*`). Both sub-modes expose the same host
  command set **[obs]** (only mode 1 is analysed here).
- Commands handled in both sub-modes:
  - `12`: NOR write. `[1..3]` address (24-bit LE), `[4]` n, `[5..]` data. Address 0x18000 or 0x30000 first triggers
    `FUN_08009cf8` erases **[?]**.
  - `13`: NOR read. Same address/length fields. The reply is the raw data with **no status byte**, sent after 2 ms.
  - `31`: UART bridge on, baud = u32 LE at `[1..4]`, forwarded length = pkt[63].
  - `33`: same, but forwarded length = USB transfer length.
  - `32`: bridge off.
  - `35`: reboot.
  - Bridge escape: `"2STOP"` at **bytes [0..4]** (driver 2 expects it at [1..5]).

### 2.3 Mode-1 command table (`FUN_08020e24`, sub-mode 1)

Notation: `a16` = `[1] | [2]<<8`. `S1` = `[1],[2]` and `S2` = `[3],[4]` are **"SFR writes"** executed as
`MOV direct,#imm` (opcode 0x75): the first byte of each pair is the **value**, the second the **SFR address**. For
example `S2 = A5 95` executes `MOV 95h,#0A5h` **[obs]** (`param | 0x750000`).

| Cmd | Request | Function | Effect / reply |
|---|---|---|---|
| `30` | `[1]` mode | — | `03` |
| `5A` | — | `FUN_0801de40` | line reset (§3.3) → `03` |
| `5C` | — | `FUN_0801d534` | read IDCODE (request 0x81) → `03` + u32 LE |
| `70` | `[1]` flags | — | VDD: bits 1:0 = 1 → 3.3 V (`FUN_080253fc`), 2 → 5 V (`FUN_08025480`), 0/3 → off (`FUN_080256d8`). Bit 3 picks the LED (1 = OK, 0 = FAIL; bit 2 is applied first and then overridden). Bit 7: wait 5 ms, ADC conversion (`FUN_0802244c(9)`) → `_DAT_2000081E`. Reply `03`, `[1]` = PC8 input level, `[2..3]` = ADC value (0 when bit 7 is clear) |
| `71` | `[1..2]` clock delay *d* (u16, only the low byte is used by the loop), `[3]` connect timeout in 10 ms ticks, `[4]` unused, `[5..6]` poll limit *N* (u16), `[7]` reset-pin config, `[8..10]` passed to a stub (`FUN_08006846` returns 0) | `FUN_0800beb4` | `[7]` bit 7 = 0 → PB2 (nRESET) input (released). Bit 7 = 1 → PB2 output, level = bit 6. Reply `03`. RAM defaults before any `71`: *d* = 8, timeout = 0xE8, *N* = 10 (`hclink_ram.bin` 0x20000810…) |
| `72`, `76` | — | — | `03` |
| `73` | — | — | wait 5 ms, ADC, convert (`FUN_0800a0e0`) → `03` + u16 **[inf: VDD measurement]** |
| `80` | `[1]` SFR start, `[3]` n | `FUN_0801d4fa` | read SFR/direct bytes (`MOV A,dir` + read A; A is saved and restored) → `03` + n bytes |
| `81` | `[1]` start, `[3]` n, `[4..]` data | `FUN_0801faa0` | write SFRs (`MOV dir,#val`) |
| `82` | `[1]` start, `[3]` n | `FUN_0801d490` | read IDATA through R0: `MOV R0,#a` / `MOV A,@R0`. A and R0 are saved and restored; reading address 0 returns the saved R0 |
| `83` | `[1]` start, `[3]` n, `[4..]` data | `FUN_0801fa34` | write IDATA: `MOV R0,#a` / `MOV @R0,#v` (0x76). R0 and A restored |
| `84` | `a16` address, `[3]` n | `FUN_0801d600` | read XDATA (burst, access mode 5) → `03` + n bytes |
| `85` | `a16`, `[3]` n, `[4..]` data | `FUN_0801fc24` | write XDATA (burst, access mode 3) |
| `86` | S1, S2, `[5..6]` address, `[7]` n (normally 32) | `FUN_0801d254` | **read code flash** through a 1 KB cache (§4.1) → `03` + n bytes |
| `87` | S1, S2, `[5..6]` address, `[7]` n, `[8..]` data | `FUN_0801f69c` | **program code flash**, 1 KB buffered (§4.2) |
| `88` | S1, S2, `[5..6]` address | `FUN_0801c780` | **erase** (one "program" cycle in the mode set up by S1/S2, §4.3) |
| `89` | `a16`, `[3]` mode | `FUN_0801d99c` | access mode := 0, `MOV DPTR,#a16`, then access mode := `[3]` if non-zero |
| `8A` | `[1]` n | `FUN_0801dc94` | burst read n bytes in the current mode → `03` + data |
| `8B` | `[1]` n, `[2..]` data | `FUN_0801fda0` | burst write n bytes in the current mode, with no status polling (70 µs after byte 0, 5 µs at the end) |
| `8C` | like `87` | `FUN_0801f754` | **fast program**, 128-byte buffer (§4.2) |
| `90` | `[1..4]` expected ID (u32 LE), `[5..12]` password (only `[5..8]` used, u32 LE), `[13]` power/reset flags, `[14]` time in 25 ms units | `FUN_0801c544` | **connect** (§3.6). `03` + ID / `05` + last ID / `06` + ID |
| `91` | — | `FUN_0801dfe0` | CTRL = 0x56, wait for halted → **step** **[inf]** |
| `92` | — | `FUN_0801d76c` | CTRL = 0x54, wait, then CTRL = 0x50 → **run** **[inf]** |
| `93` | — | `FUN_0801e074` | CTRL = 0x54, wait → **halt** **[inf]** |
| `94` | `[1]` k, `[2..]` k × 10-byte entries | `FUN_0801de6c` → `FUN_0801decc` | set hardware breakpoints (§3.5) |
| `95` | — | `FUN_0801cbf8` | CTRL = 0x74, 1 ms, CTRL = 0x54, wait → **reset and halt** **[inf]** |
| `96` | — | `FUN_0801dc3c` | `03` + STATUS bit 3 (halted) |
| `97` | — | `FUN_0801dd38` | `03` + STATUS bit 10 **[?: breakpoint hit]** |
| `98` | `[1]` k, `[2..]` k × 3 bytes | `FUN_0801d834` | execute k raw 24-bit instructions. Entry bytes `[b0,b1,b2]` → IR = `b2<<16 \| b1<<8 \| b0`, so b2 is the opcode |
| `99` | — | `FUN_0801d5c0` | `03` + register 0x0F (16-bit) **[?]** |
| `9A` | `[1..2]` u16 | `FUN_0801fc10` | execute `LJMP a16` (0x02): set PC |
| `9B` | — | `FUN_0801d214` | `03` + A (request 0x03, 8 bits) |
| `9C` | — | `FUN_0801f684(?)` | `MOV A,#r0`; r0 is undefined at the call **[?]** |
| `9D` | — | `FUN_0801c4ac` | clear breakpoints 0–3 (`FUN_0801decc(0xF8\|i, 0…)`) |

---

## 3. Two-wire wire protocol (sub-mode 1)

### 3.1 Pins and electrical behaviour **[obs]**
- **SCK = PC5** (header TCK), push-pull. **SDA = PC8** (header TDO) through the LVC245; **PC9 = buffer direction**
  (0 = MCU→target, 1 = target→MCU).
- Driving: PC9 = 0, then PC8 output push-pull 50 MHz (GPIOC_CRH nibble 0 = 3).
  Releasing: PC8 ODR = 1, PC9 = 1, then PC8 input with pull (nibble = 8; the pull is **up** because ODR = 1).
- `DAT_20000830` = 1 while SDA is released. The next request or write first performs a turnaround (§3.2 step 1).
- Signal levels follow the HC-LINK VDD (the shifter is powered from it), so VDD must be on (existing notes).

### 3.2 Clock primitive `FUN_08023104` (disassembly) **[obs]**
```
delay(d); SCK=1; delay(d); SCK=0          d = byte at 0x20000810 (cmd 71 [1])
delay(n): r0=n; do { nop } while (r0-- != 0)   // n+1 passes, ~4 instructions each (0x08013104)
```
- Data is changed **after a falling edge** (just before the next clock call) and the target samples it on the
  **rising** edge **[inf]**.
- The host samples SDA **right after the previous falling edge**, before calling the clock. So the target must
  drive each bit from the preceding rising edge through that falling edge. This is the same edge usage as ARM SWD
  **[inf]**.
- Timing: at 72 MHz (SysTick delays use 9 ticks/µs = HCLK/8 → HCLK = 72 MHz **[obs]**), one loop pass is about
  6–13 cycles depending on flash wait states. Estimate for *d* = 7: **0.8–1.6 µs per half period [inf]**. The logic
  capture of HC-Programmer's attempt (*d* = 7) measured **≈300 kHz SCK, SDA changing 0.3–0.9 µs after falling edges**
  **[obs]** (existing notes). A clone should make the half period configurable. 1.5 µs reproduces the stock
  behaviour.
- Fixed delays: **2 µs** after releasing SDA, before the turnaround clock (`FUN_08008a98(2)`, SysTick µs delay)
  **[obs]**.

### 3.3 Line reset `FUN_0801de40` (= `FUN_0801e234` + 5 clocks) **[obs]**
SDA driven **high**, **65 clocks**, then SDA low, **5 clocks**. Afterwards SDA is driven low and SCK is low.
Together with one failed ID request this gives the **84-clock repeating cycle** seen in the capture: 65 ones +
5 zeros + 11 request bits + turnaround + 2 ACK bits. Read as "released ones" on a dead line, that is
`0×5 1×2 0×6 1 0` followed by about 69 ones **[obs]**.

### 3.4 Transaction format **[obs]**

**Request** (`FUN_0801fedc(req)`), always driven by the host:
```
[if SDA was released: SDA=0 (driven), 1 clock]        turnaround
SDA=1, 1 clock                                        start
8 bits of req, LSB first, 1 clock each
SDA=0, 1 clock                                        stop
SDA=1, 1 clock                                        park
release SDA (PC9=1, PC8 input pull-up), wait 2 us, 1 clock   turnaround
ACK: 2 bits, sampled before each clock, LSB first
```
- ACK value `ack = b0 | b1<<1`. **OK = 1** (first bit 1, second bit 0).
- `ack = 2` = fault or wait: the caller recovers with a write of `01` to register **0x0C** (abort/clear sticky
  **[inf]**).
- `ack = 3` = nobody driving (pull-up) → error.
- The function returns ≠ 0 on any non-OK ACK.

**Read data** (`FUN_0801dde0(n)` + `FUN_0801de20`): n bits sampled LSB first (sample, then clock), then one parity
bit (sampled and clocked, **not checked**). SDA stays released.

**Write data** (`FUN_0801fe58(v,n)` + `FUN_0801ffa4(p)`): turnaround (SDA = 0 driven, 1 clock), n bits LSB first,
then one parity bit, then SDA = 0. **Parity = even** (XOR of the data bits). It is computed by `0x0801c518` (8-bit),
`0x0801c4e8` (16-bit) or `0x0801c4fe` (32-bit).

**Burst** (requests 0x03 / 0x82 after register 0x0A was set): per byte 8 data bits + parity, plus **one extra idle
clock between bytes** (not after the last byte).

### 3.5 Request codes (the 8-bit "address" field) **[obs]** (`tools/re/argscan.py`)

| Req | Dir / width | Use |
|---|---|---|
| `81` | R 32 | **IDCODE** (e.g. 0x736A6808 expected for the HC89S003 session) |
| `90` | W 32 | **ICP password** (from `90` cmd `[5..8]`) **[inf: the 32-bit password from the HC89 datasheet]** |
| `12` | W 32 | fixed key instead of the password: 0xC5A96C85 if `DAT_2000086C` bit 7 is set, else 0xF0F4FF79. Used only when `(DAT_2000080C & 0x60) ≠ 0` and not online (offline image path) |
| `84` | W 16 | **CTRL** (debug control) |
| `05` | R 16 | **STATUS**. "Done/halted" = `(st & 0x0A) == 0x08`. The values 0x0000 and 0x07FF are treated as invalid |
| `88` | W 24 | **instruction register**: 8051 instruction `op<<16 \| b1<<8 \| b2` (sent LSB first, so b2 goes out first) |
| `03` | R 8 | **data out**: A after an instruction, or the stream in burst modes |
| `82` | W 8 | **data in**: stream byte in burst/program modes |
| `06` | W 8 | **access mode**: 0 off · 2 code-flash program/erase · 3 XDATA write · 4 code read (MOVC) · 5 XDATA read |
| `0A` | W 8 | **burst count**: `0x80 \| (n−1)`, or 0 = off |
| `0C` | W 8 | abort/clear, value `01` |
| `0F` | R 16 | unknown status (cmd `99`) **[?]** |
| `A0 22 24 A6`, `28 AA AC 2E`, `30 B2 B4 36`, `B8 3A 3C BE` | W8, W16, W24, W24 | **hardware breakpoints 0–3**. Codes come from the table at 0x20000834 (initialised RAM) **[obs]**. Fields per `FUN_0801decc(i, a, b, c, d, e)`: W8 = e, W16 = `a<<8\|b`, W24 = c, W24 = d (meaning **[?]**). Quirk: the two 24-bit fields get parity over their **low 16 bits only** **[obs]** |

**CTRL values used [obs]** (meanings **[inf]**):

| Value | Used in | Inferred meaning |
|---|---|---|
| 0x34 then 0x14 | connect | enter debug / halt |
| 0x54 | halt; also step 1 of run and reset | halt |
| 0x50 | after 0x54 | run |
| 0x74, 1 ms, 0x54 | reset + halt | reset + halt |
| 0x56 | step | single step |
| 0x57 | after every injected instruction, then poll STATUS | execute instruction, wait |
| 0x17 | `FUN_0801d93c` | execute instruction without waiting / resume |

### 3.6 Instruction-injection layer **[obs]**
`exec(ins)` = `FUN_0801d868`:
1. Write `88` ← `ins` (24 bits).
2. Write `84` ← 0x0057.
3. Poll `05` until `(st & 0x0A) == 8`, at most *N* reads (cmd `71` `[5..6]`). More → error.

Helpers built on it:

| Helper | Instructions |
|---|---|
| read A | `03` (R8) |
| set A (`FUN_0801f684`) | `74 xx` |
| read direct (`FUN_0801d5a0`) | `E5 dir`, then read A |
| read IDATA (`FUN_0801d574`) | `78 a` (MOV R0,#a), `E6` (MOV A,@R0), read A |
| write SFR | `75 dir val` |
| write IDATA | `78 a`, `76 v` |
| save context (`FUN_0801c328`) | A, DPL (`E5 82`), DPH (`E5 83`) |
| restore context (`FUN_0801d730`) | `90 hh ll` (MOV DPTR), `74 A` |

### 3.7 Connect / entry sequence `FUN_0801c544` (host cmd `90`) **[obs]**
1. If expected ID = 0x736A6815: return immediately. No reply code is written, so the reply byte 0 is stale
   **[obs]** (that part is excluded on this transport **[inf]**).
2. **Power/reset** from `[13]` = flags, `[14]` = t:
   - flags bit 7 = 0 (`FUN_080124bc`): if t ≠ 0, VDD off (`FUN_080256d8`, includes 50 ms), wait **t × 25 ms**,
     VDD on with mode = flags & 3 (1 = 3.3 V, 2 = 5 V, 0/3 = stays off). If t = 0, power is not touched.
   - flags bit 7 = 1 (`FUN_080124f8`): VDD on (mode 1 = 3.3 V, else 5 V). PB2 = bit 6 for t × 25 ms, then PB2
     inverted. So bit 6 = 0 gives an active-low reset pulse.
   - Captured: `01 02` = off 50 ms, wait 50 ms, then 3.3 V.
3. Start TIM4 (PSC 719, ARR 1000 → **10 ms tick**, `_DAT_200006FA++` in IRQ30 **[obs]** from the handle at
   0x20003208).
4. **Loop, starting immediately after VDD-on** (it catches the chip while it boots):
   line reset (65×1, 5×0) → request `81`, read 32 bits + parity.
   - Leave the loop when the value equals the expected ID **twice in a row**.
   - If ticks > timeout (cmd `71` `[3]`): reply `05` + the 2nd non-zero value seen (u32 LE).
5. Stop TIM4. Write `90` ← password (32 bits, parity), or `12` ← fixed key on the offline path.
6. `84` ← 0x0034, then `84` ← 0x0014, then poll `05` until halted (≤ *N*). Any failure → `06` + ID. Success →
   `03` + ID.

Recovery on a WAIT/FAULT ACK at any step: `0C` ← `01`.

---

## 4. Flash algorithms as run by the HC-LINK (sub-mode 1)

The HC-LINK knows no HC89 flash-controller details. The host supplies two SFR writes (S1, S2) that put the target
into the right mode, and the HC-LINK streams bytes in access mode 2 or 4 **[obs]**. The S1/S2 values HC-Programmer
uses are in its encrypted `DEV/FLASH/*.dll` files **[?]**. 0x95A5 (`MOV 95h,#0A5h`) is special-cased in firmware
(an info/option area, 128-byte window **[inf]**).

### 4.1 Read code (`86`, `FUN_0801d254` → `FUN_0801d31c`)
- On the first packet of a window (buffer offset 0) the firmware fills a RAM cache at 0x2000749C. The window is
  8 × 128 bytes = 1 KB from the given address, or a single 128-byte chunk when S2 = 0x95A5.
- Each chunk:
  1. Save A/DPTR.
  2. `exec(75 S1)`, `exec(75 S2)`, `exec(90 addr)`.
  3. `0A` ← 0x80|127, `06` ← 4, request `03`.
  4. 128 × (8 bits + parity + gap clock).
  5. `06` ← 0, `exec(75 S1)`, `exec(75 S2.addr,#00)` (key cleared), restore DPTR/A.
- Each packet returns `n` bytes from the cache and advances the offset. The cache is dropped when the offset reaches
  1 KB (128 for 0x95A5) or when `n ≠ 32`. **The address in later packets is ignored**: the host must read
  sequentially in 32-byte steps **[obs]**.

### 4.2 Program (`87` → `FUN_0801f934`; fast `8C` → `FUN_0801f808`)
- Packets append data to the 0x2000749C buffer. The start address is latched from the first packet.
- Flush happens when the buffer reaches 1 KB (`87`) / 128 bytes (`8C`), or on a packet with `n ≠ 32`, or when
  S2 = 0x95A5. Only the flushing packet returns a real result (`03`/`04`); the others return `03`.
- `87`, per flush:
  1. Save context, `exec(75 S1)`, `exec(75 S2)`, `exec(90 start)`, `06` ← 2.
  2. For each byte: request `82` + byte + parity, then poll `05` until `(st & 0x0A) == 8`; more than *N* polls
     → fail.
  3. Chip codes `[1]` of the `90` command = 0x16, 0x2A or 0x2B: a byte that needs more than 128 polls counts as
     "slow". More than 10 slow bytes in a row → fail.
  4. `06` ← 0, re-apply S1, clear S2 (`MOV S2.addr,#0`), restore context.
- `8C` (fast):
  1. `exec(75 94 05)`, `exec(75 95 01)`, S1, S2, DPTR, `06` ← 2.
  2. Burst `0A` ← 0x80|(n−1), request `82`, then n bytes back to back with gap clocks. **No status polling**:
     70 µs after the first byte, 5 µs at the end.
  3. `0A` ← 0, `exec(75 94 05)`, `exec(75 95 00)`, S1, clear S2, restore context.
  
  SFR 0x94/0x95 are a flash-controller mode/key pair **[inf]**.

### 4.3 Erase (`88`, `FUN_0801c780`)
`exec(90 addr)`, `exec(75 S1)`, `exec(75 S2)`, `06` ← 2, one programmed byte `00` with status polling (as in 4.2),
`06` ← 0, re-apply S1, clear S2. Sector vs. chip erase is selected by S1/S2 **[inf]**.

### 4.4 Verify
There is no verify command on the HC-LINK side. The host reads back with `86` and compares **[obs]** (none exists
in the handler) **[inf]**.

### 4.5 Timeouts summary **[obs]**

| Limit | Value |
|---|---|
| Connect | cmd `71` `[3]` × 10 ms (captured 0xF4 → 2.44 s) |
| STATUS polls per instruction/byte | cmd `71` `[5..6]` (captured 1000, RAM default 10) |
| Slow-byte rule | > 128 polls counts as slow; > 10 slow → fail (chip codes 0x16/0x2A/0x2B only) |

---

## 5. NOR-flash offline image store (MX25L on SPI1, CS = PA15)

**SPI primitives [obs]:**
- `FUN_0801bce8(buf, addr, n)`: CS low, `03 a23..a0`, read n bytes, CS high.
- `FUN_0801bfa0`: page program (WREN `FUN_0801bf0c`, status wait `FUN_0801bee4`, command `02`) in 256-byte page
  pieces, then 16-byte chunks.
- `FUN_0801bd34`: chip erase (`60`).

**Driver-2 access [obs]:** `F4` read 64 bytes, `F6` + 16 packets write 1 KB, `FE` erase all and set the marker byte
`02` at 0x7FFFF (512 KB part **[inf]**).

**Driver-0 access [obs]:** `12`/`13` (24-bit LE address, up to about 59 bytes per packet).

**Offline (ARM) image layout**, read by `drv2_slot1` = `FUN_08005e68` (offsets into the first 0xC00 bytes, which
are loaded to 0x200045CC) **[obs]**:

| NOR offset | Content |
|---|---|
| 0x13–0x16 | image size, u32 **big endian** (clamped to 0x40000) → `_DAT_200009DC` |
| 0x18 | flash-algorithm family (as `EB [3]`) |
| 0x1E | VDD mode (as `EC`) |
| 0x27–0x28 | u16 LE → `_DAT_200009F0` |
| 0x35 | flags. Bit 2 selects the 9-byte-record region check (`FUN_080111c4(0x10000, 0x17FF0)`) |
| 0x3D–0x44 | 8 bytes → 0x200007D4 (key/serial seed **[?]**) |
| 0x45–0x46 | u16 LE → `_DAT_200009F2` |
| 0x47 | → `DAT_200009EC` |
| 0x49–0x4C | u32 BE → `_DAT_200009F8` |
| 0x60, 0x63 | `EB [5]`, `EB [6]` |
| 0x0000–0x0BFF | header area, CRC'd with bytes 0x27–0x28 treated as 0 (`FUN_080070a8`) |
| 0x1E00–0x1FFF | config block. CRC over the block with bytes 0x12–0x13 treated as 0 (`FUN_080071cc`) must equal its u16 at +0x12. The CRC of 0x0000–0x0BFF is stored at +0x14 |
| 0x2000.. | image data (0x2000 bytes read to 0x20003DCC at load **[obs]**, rest streamed) |
| 0x8000–0xBFFC, 0xC000–0xFFFC | append-only 4-byte record logs: the first erased word marks the end (`FUN_08011378`, `FUN_08011068`) → probably the programming counter / limit **[inf]** |
| 0x10000–0x17FF0 | 9-byte records (8 data bytes + checksum), used when flags bit 2 is set → serial-number log **[inf]** |

CRC routine: `FUN_0800a0a4` (Ghidra output empty). The table at 0x0802BB24 starts `0000 1021 2042 3063` =
**CRC-16/CCITT polynomial 0x1021** **[obs: table]**. Initial value and reflection are not checked **[?]**.

---

## 6. Minimal reimplementation recipe (HC89 two-wire, from §3–4)

```
clk():          wait(T); SCK=1; wait(T); SCK=0                       # T ≈ 1.5 µs
drive(b):       if released: SDA=0 out; clk(); released=0
                SDA=b
line_reset():   drive(1); 65×clk(); SDA=0; 5×clk()
request(r):     if released: SDA=0 out; clk()
                SDA=1; clk(); for i in 0..7: SDA=(r>>i)&1; clk()
                SDA=0; clk(); SDA=1; clk()
                release (pull-up); wait 2 µs; clk()
                a0=SDA; clk(); a1=SDA; clk()
                if a0|a1<<1 == 2: write(0x0C, 1, 8)
                return a0|a1<<1 == 1
read(n):        v=0; for i: v|=SDA<<i; clk();  SDA(parity); clk(); return v
write(r,v,n):   request(r); SDA=0 out; clk(); n bits LSB first; SDA=parity(v); clk(); SDA=0
exec(ins):      write(0x88, ins, 24); write(0x84, 0x57, 16)
                repeat read(0x05) until st&0x0A == 8
connect(id,pw): power-cycle; loop { line_reset(); x = request(0x81) ? read(32) : 1 }
                until x == id twice
                write(0x90, pw, 32); write(0x84, 0x34, 16); write(0x84, 0x14, 16); wait halted
read_code(a,n): save A,DPL,DPH; exec(75 S1); exec(75 S2); exec(90 a)
                write(0x0A, 0x80|(n-1), 8); write(0x06, 4, 8)
                request(0x03); n×{read(8); clk() between bytes}
                write(0x06, 0, 8); restore
program(a,buf): …; write(0x06, 2, 8); for b: write(0x82, b, 8); poll 05; …; write(0x06, 0, 8)
```
"poll 05" = `request(0x05)` + `read(16)`. The parity bit after `request(0x03)` data is read but ignored, as the
stock firmware does.

---

## Open questions

1. CTRL (0x84) bit meanings, STATUS (0x05) bits other than 1 and 3 (bit 10 = breakpoint?), and register 0x0F.
   These need a live HC89 or the HC89 datasheet's OCD chapter (not public as far as checked).
2. The S1/S2 SFR pairs HC-Programmer sends for read, program and erase per part (encrypted `DEV/FLASH/*.dll`). A
   capture of a working HC-Programmer session would give them directly.
3. The real SCK frequency at a given *d* (cycles per delay-loop pass on this board). The capture said about 300 kHz
   at *d* = 7, the cycle estimate says up to about 600 kHz.
4. Why ID 0x736A6815 is refused, and what the chip codes 0x16/0x2A/0x2B (slow-byte rule) are.
5. Breakpoint register field meanings (`FUN_0801decc` arguments) and the 16-bit-parity quirk on 24-bit fields:
   does the target ignore parity?
6. Driver 2: what HC-Programmer puts in packet byte 0, and the exact layout of the flash-algorithm tables at
   0x2000016C…0x2000019C (DAPLink `program_target_t` **[inf]**).
7. NOR: CRC-16 parameters, the meaning of header fields 0x27, 0x45, 0x47 and 0x49, the 0x2000.. data layout, and
   what `FUN_08009cf8` erases for driver-0 `12` at 0x18000/0x30000.
8. Sub-mode 0 (4-wire JTAG transport for the same command set) was not analysed: IR codes and pin use
   (TMS PB1 / TDI PB0 per earlier notes).
