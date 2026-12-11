> Superseded by docs/20-flash-hc89.md, docs/21-arm-hc32.md, docs/30-otp-mtp.md, docs/40-riscv-hc32w.md and docs/50-common.md; kept as evidence trail.

# HC-LINK V5 (LINK V1.0.0.14): drivers 1 and 4, the ARM algorithm tables (driver 2), driver 0's JTAG sub-mode, driver slots and common items

Companion to `20-driver2-hc89-two-wire.md` (driver 2 USB table, driver 0 two-wire mode, NOR primitives). Static
analysis only: Ghidra pseudocode `re/link_app_pseudo/functions/`, raw Thumb disassembly of
`re/hclink_stock_flash_256k.bin` (helper `tools/re/thumbdis.py <addr> [<end>|+len]`, `-b <addr> <n>` = hex dump),
RAM dump `re/hclink_ram.bin`, HC-Programmer `DEV/*.ini`, `DEV/Mcu.ini`, `Doc/Manual.pdf`. No hardware or USB access, no REA.
Tags: **[obs]** read directly from code/data · **[inf]** inferred · **[?]** unknown. "p[n]" = byte n of the
64-byte OUT report (copied to 0x200053CC), "r[n]" = byte n of the IN report (buffer 0x2000540C, sent with
`FUN_080253a0(buf,len)`).

Conventions used below **[obs]**:
- Delays: `FUN_08008a98(n)` = n µs, `FUN_08008a54(n)` = n ms (SysTick at HCLK/8 = 9 MHz), `FUN_08008a40(n)` = n × 25 ms.
- TIM4 (`main` → `FUN_08021f60(1000, 719)`): PSC 719, ARR 1000 → **10.01 ms tick**, counter 0x200006FA (IRQ30
  `0x080220a4`), started/stopped with `FUN_08021f10` / `FUN_08021f48`. All "ticks" below are these.
- `FUN_08016104(port,mask)` = set (BSRR), `FUN_08017104` = clear (BRR), `FUN_0800ad80` = read IDR.
  GPIOA 0x40010800, GPIOB 0x40010C00, GPIOC 0x40011000.
- Replies are one 64-byte IN report. The reply buffer is never cleared, so unused bytes are stale.

---

## 0. Which driver serves which chip series [inf, strong]

`Choice n` = the series index of HC-Programmer's `DEV/Mcu.ini` `[SERIES]` list:

| n | Mcu.ini series | Driver evidence |
|---|---|---|
| 0 | FLASH (HC88/HC89/HC8/SQ8F, 8051) | 8051 instruction injection; HC-Programmer sends `Choice 00` for HC89 (draft 20) **[obs]** |
| 1 | OTP (HC15P/HC16P/HC18P/SQL…) | VPP programming + RC-oscillator calibration + rolling code (§2) |
| 2 | ARM (HC32F0/F1/AT/F8/F4) | DAPLink flash algorithms; `EB` family byte = `Serial` of `DEV/ARM/*.ini` (§3) **[obs]** |
| 3 | MTP (HC18M/HC18E) | VPP, same command set as 5/6 (existing notes) |
| 4 | RISC-V (HC32W58xx/68xx) | UART ISP, OTP area 0x1F803Fxx, RAM applets at 0x20000000 (§4) |
| 5, 6 | (no series index) | variants of 3 with other low-level routines **[?]** |

---

## 1. Driver 0: additions to draft 20

### 1.1 Corrections / additions to draft 20 **[obs]**

- **Reboot commands use `NVIC_SystemReset`, not the watchdog.** Every "reboot" path (driver 0/1 `35`, drivers 2/4 `E8`,
  ASCII `Update`) disconnects USB (`FUN_08029440(0)` → `FUN_08022cc4(0)`: USB CNTR = FRES|PDWN, **PC10 high**), then
  `DSB; AIRCR = (AIRCR & 0x700) | 0x05FA0004; DSB; b .` (e.g. driver 0 at `0x08021c5e`; each of the ten DSB pairs
  in the app has the 0x05FA0004 literal next to it). Ghidra drops the AIRCR store. No IWDG use by the LINK
  application was found; the IWDG accesses at 0x0802A0xx–0x0802BBxx are inside target flash algorithms (§3).
- `12` (NOR write) erases: address 0x018000 → 64 KB blocks 0x10000, 0x20000, 0x30000, 0x70000 (`FUN_08009cf8(n)` =
  SPI 0xD8 at (n−1)·0x10000) and then writes **0x00 to NOR 0x7FFFF**; address 0x030000 → block 0x30000 again.
  NOR 0x7FFFF is the **power-on driver index** (§5.1).
- In sub-mode 1 an unknown command gets **no reply at all**; in sub-mode 0 it gets `04`. If 0x20000818 is neither 0
  nor 1 nothing but the bridge/reset tail (`31`–`35`) answers.

### 1.2 Sub-mode 0 (`30 00`, power-on default): 4-wire JTAG transport **[obs]**

Pins: **TCK = PC5, TMS = PB1, TDI = PB0, TDO = PC8** (input; connect sets PC9 = 1, PC8 input pull and **PA6 = 0**).
One bit: set TMS/TDI · delay(d) · sample TDO · (last bit: TMS = 1, delay(d)) · TCK = 1 · delay(d) · TCK = 0.
delay(d) = `FUN_08013108(d)`, d = cmd `71` p[1] (same loop as the two-wire clock). TDO is sampled while TCK is low.

| Routine | TMS path | Function |
|---|---|---|
| `FUN_0800e93c` | 1 ×5, 0 | TAP reset → Run-Test/Idle (cmd `5A`) |
| `FUN_0800ec98` | 1 ×5 | stay in Test-Logic-Reset (cmd `5B`) |
| `FUN_0800cfec(v,n)` | 1,0,0, n bits (TMS = 1 on the last), 1, 0 | DR scan, LSB first, returns captured bits |
| `FUN_0800d840(v,n)` | 1,1,0,0, n bits, 1, 0 | IR scan (IR length **4**) |
| `FUN_0800d5d0`, `FUN_0800d1d4` | | fixed 4-bit IR / 8-bit DR variants |

Instructions: **IR 1** = IDCODE (32), **IR 6 / IR 7** = host key words (32 each), **IR 3 / IR 4** = fixed keys of the
offline path, **IR 0xA** = memory stream (one 8-bit DR scan per byte), **IR 0xB** = debug-register access: an 8-bit DR
scan with the register address, then a DR scan with the data. The current IR is cached in 0x20000822.

Register map behind IR 0xB, with the two-wire request code from draft 20 §3.5 for comparison:

| JTAG addr | Width | Two-wire req | Use |
|---|---|---|---|
| 0x80 | 11 | `84` (16) | CTRL |
| 0x81 | 11 | `05` (16) | STATUS; done when `(s & 0x0A) == 8`, 0x000/0x7FF = no target |
| 0x83 | 8 | `03` | A |
| 0x85 | 16 | `0F` | cmd `99` value, the PC **[inf]** |
| 0x86 | 24 | `88` | instruction (opcode in bits 23..16) |
| 0x88 | 8 | `06` | access mode (0, 2, 3, 4, 5) |
| 0x8C/0x8E/0x90/0x92/0x94 + 10·i | 8/8/23/23/8 | table 0x20000834 | hardware breakpoint i = 0…7 (two-wire: 0…3) |

`exec(ins)` = `FUN_0800e4c4`: reg 0x86 ← ins, reg 0x80 ← 0x57, poll reg 0x81 (≤ N). Burst streams have no count
register in JTAG mode: after setting the access mode the firmware selects IR 0xA and does one 8-bit DR scan per byte
(`FUN_0800e16c`, `FUN_0800fe1c`, `FUN_0800e398`). In code-program mode each byte is followed by a STATUS poll
(`FUN_0800fd64`). Read-code windows are 1 KB (128 B for S2 = 0x95A5), as in two-wire mode.

Connect (`FUN_0800cdf4`) is the same as draft 20 §3.7, except: TAP reset + IR 1 + 32-bit DR per try; unlock =
IR 6 ← key bytes 5..8, **IR 7 ← key bytes 9..12** (both words are used here); offline keys IR 3 ← 0xF0F4FF79,
IR 4 ← 0 (or IR 3 ← 0x55AAFFF7, IR 4 ← 0xF0F4FF79 for ID 0x736A6806 when the stored chip name is "105" and not "…A").
Power: bit 7 = 0 path is `FUN_0800688c` (as `FUN_080124bc`), bit 7 = 1 path `FUN_080068c8` (mode 3 = off here,
5 V in the two-wire variant).

### 1.3 Commands that exist only in sub-mode 0 **[obs]**

| Cmd | Request | Reply |
|---|---|---|
| `45`, `60` | — | `03` |
| `5B` | — | TMS high 5 clocks → `03` |
| `5D` | `5D n v0 v1 v2 v3` | raw IR scan of n bits → `03` + 4 captured bytes |
| `5E` | `5E n v0 v1 v2 v3` | raw DR scan of n bits → `03` + 4 bytes |
| `5F` | `5F k` + k × `{L v0 v1 v2 v3}` from p[2] | k raw scans (L bit 7 = IR, else DR; L & 0x7F bits) → `03` + 4 bytes each |
| `74` | — | `03` + 8 bytes copied from flash 0x08008008–0x0800800F (code bytes in this build: `56 d1 20 e0 25 b9 5f ea`), length 9 |
| `8C` | — | not handled in sub-mode 0 → `04` |

Sub-mode 0 routine per shared command: `80` `0x0800e2a2`, `81` `FUN_0800fd36`, `82` `0x0800e238`, `83` `FUN_0800fcca`,
`84` `FUN_0800e398`, `85` `FUN_0800fe1c`, `86` `FUN_0800e0bc`, `87` `FUN_0800fb7c`→`FUN_0800fc20`, `88` `FUN_0800d280`,
`89` `FUN_0800e570`, `8A` `FUN_0800e780`, `8B` `FUN_0800fea0`, `90` `FUN_0800cdf4`, `91` `FUN_0800ea80`,
`92` `FUN_0800e420`, `93` `FUN_0800eae0`, `94` `FUN_0800e978`, `95` `FUN_0800d54c`, `96` `FUN_0800e734`,
`97` `FUN_0800e7a0`, `98` `FUN_0800e490`, `99` `FUN_0800e368`, `9A` `FUN_0800fe08`, `9B` `FUN_0800e08c`,
`9C` `FUN_0800fb64`, `9D` `FUN_0800cdc0` (bits 0–7 of p[1]), `5C` `FUN_0800e2dc`.

---

## 2. Driver 1 (`Choice 1`): OTP series, VPP programming with RC calibration

The handler `FUN_08019d40` switches on **p[0]**. Most commands only set parameters. The work is done by the
**standalone cycle** `FUN_08013940` (slot 2), started by `42` or the button **[obs]**. Error codes in its reports
match the manual's table: 1 chip absent, 2 blank check, 3 program, 4 verify, 5 calibration, 6 option, 8 rolling code,
0xF count limit **[obs]** codes / **[inf]** meaning. Same scheme as drivers 3/5/6 (entry key 0x2AD5, VPP levels via
PB13/PB14/PB15, see `00-existing-notes.md`), with its own copy of the routines (0x08013xxx–0x08019xxx).

Pins: **PGC = PC5** (header TCK), **PGD = PC8** (header TDO, PC9 = direction), VDD/VPP per existing notes, **PA6**
high during calibration when param[1] bit 0 = 1 (calibration clock "PCK" in the manual's OTP pin list **[inf]**).
Calibration frequency measurement uses TIM2/TIM3 capture (IRQ28 `0x08021e6c`, IRQ29 `0x08021ec4`) **[obs]**.

### 2.1 Parameter block: cmd `01`, p[1..32] → RAM 0x20008398 **[obs]**

| Offset | Use |
|---|---|
| 0 | VPP level for `FUN_08025c44`: 1/other → PB14, pot 0x45; 2 → PB13, 0x42; 3 → PB15, 0x7F. Also cmd `22`: 0 → low VDD (pot 0x40, `FUN_0802571c`), else 5 V |
| 1 | bit 0: PA6 high during calibration |
| 2 | program-pulse unit u: pulse = try × (u+1) × 5 µs |
| 3 | entry mode (`FUN_080141b0` / `FUN_080140d8`): **0, 2** = VDD 5 V, 5 ms, VPP on, 3 ms (+28 ms if chip byte 0x20007A80 = 0xF7), then if [24] ≠ 0: command [24] + data **0x2AD5**. **1, other** = VPP on, 5 ms, VDD 5 V, 3 ms, command [24]. **3** = VDD via the pot-0x5A path (`FUN_08025504`), VPP, 5 ms, command [24]. Width 14 with chip-byte high nibble ≠ 0xF always uses VPP first |
| 8 | data shift s: frame = value << s |
| 9 | word width w → mask 0xFFFF >> (16 − w) (0x2000091A) |
| 10 | command length in bits (only bits 0–7 of a command are sent, the mask is `(m & 0x7F) << 1`; draft 20) |
| 12 | data frame length in bits |
| 13 | parity: 0 none, 1 → even parity at bit w+1, 2 → at bit w; reads then take 2 extra clocks |
| 14, 15 | "boost" pattern (`FUN_080187b0`): [14] bits of all ones except bit [15]−1, sent after 3 failed program tries, then 3 more tries |
| 16 | command LOAD ADDRESS |
| 17 | command LOAD DATA |
| 19 | command READ (verify after programming) |
| 20 | command READ (dump, cmd `16`) |
| 22 | command BEGIN PROGRAM |
| 23 | command END PROGRAM |
| 24 | entry command |
| 25 | command used in the calibration loop |

Bytes beyond the block (0x200083B8 option flags, 0x20007A78… chip data, counters) come from the NOR image header,
not from USB **[obs]**.

### 2.2 Wire protocol **[obs]**

| Primitive | Sequence |
|---|---|
| command `FUN_08019720(c)` | [10] bits LSB first: PGD = bit, PGC = 1, 1 µs, PGC = 0, 1 µs; PGD = 0 at the end |
| data `FUN_0801978c(v)` | `(v << s) | parity`, [12] bits, same timing |
| read `FUN_080198fc(c)` | command c; release PGD (PC9 = 1, input pull-up); 16 clocks (15 if width 14 and chip-byte nibble ≠ 0xF): PGC = 1, 1 µs, PGC = 0, **sample**, 1 µs; LSB first; +2 clocks if parity; result `(bits >> s) & mask`; PGD back to output |
| read word (`FUN_080192c4`) | command [16], data = address, read with command [20] |
| program word (`FUN_08019a48`) | blank words (== mask) are only verified. Else up to 3 tries: [16] + address, [17] + data, [22], wait try×(u+1)×5 µs, [23], read with [19] and compare |
| exit (`FUN_08025e18(1,30,10)`) | VPP off (`FUN_08025c04`: PC7 low, PB7 and PA3 high, 10 ms), 10 ms, VDD off, 30 ms |

### 2.3 USB commands (`FUN_08019d40`) **[obs]**

Replies via `FUN_080203e4(x)` = `x` in r[0], 64 bytes.

| Cmd | Request | Action | Reply |
|---|---|---|---|
| `01` | `01 b0..b31` | load the parameter block | `01` |
| `02` | — | clear the run flag 0x200008F6 | `01` |
| `03` | — | clear 0x20000A83 and 0x200008F6 | `01` |
| `04` | `04 m` | m ≠ 2: set 0x20000A83 = 0x200008F6 = 1 | `01 01` |
| `06` | p[5] = 2 | — | `03` + 4 bytes of an undefined register value **[?]** (len 5), then `01` |
| `12` | `12 a0 a1 a2 n d…` (24-bit LE address, data from p[5]) | NOR write. Address 0: erase 4 KB sectors 0x0000–0x4FFF (SPI 0x20), 32 KB block 0x8000 (0x52), 64 KB block 0x70000, then **0x01 → NOR 0x7FFFF**. 0x5000: sector 0x5000. 0x1CC00: sectors 0x1C000 and 0x1D000. 0x10000: 32 KB block 0x10000 | `01` |
| `13` | `13 a0 a1 a2 n` | 2 ms, NOR read | raw data from r[0] |
| `14` | `14 vL vH c` | v → 0x200007B8, c → 0x200009A8 (calibration target **[inf]**) | `01` |
| `15` | as `14` | same | a report with an undefined length argument **[?]** |
| `16` | `16 aL aH x n` | 2 ms, read n/2 words from address a | 16-bit LE words from r[0] |
| `20` | `20 b1..b5` | p[1..5] → 0x200008F0; chip entry per [3]; then VPP off (VDD stays) | `01` |
| `21` | — | exit (VPP off, VDD off) | `01` |
| `22` | — | VDD per param[0], 5 ms | `01` |
| `24` | — | VPP on (`FUN_08025c44`), 157 ms | `01` |
| `35` | — | 200 ms, reset (§1.1) | none |
| `42` | — | reply first, then 0x200008F7 = 1 → slot 2 runs one standalone cycle | `00` |
| `70` | `70 f` | LED: bit 2 → 1 else 2, then bit 3 → 1 else 2 (bit 3 wins); VDD: bits 1:0 = 1 → 3.3 V, 2 → 5 V, else off | `01` |
| `72` | — | — | `03` (len 21) |
| `74` | — | — | `03` (len 9) |

Standalone-cycle report: failure `01 code` (red LED, VDD/VPP off). Success `00`, or `00 c3 c2 c1 c0` with the
calibration result when calibration is enabled. It programs from NOR in 512-word blocks (`FUN_08018838`), verifies
(`FUN_08019894`), writes option/calibration words, and counts passes in NOR **[obs]** structure, details **[?]**.

---

## 3. Driver 2 (ARM HC32): flash-algorithm tables and SWD execution (extends draft 20 §1)

### 3.1 `EB` family → `DEV/ARM/*.ini` `Serial` **[obs]**

`EB [3]` selects one of five tables of three pointers in initialised RAM. `[4]` (0..2) picks the entry, which goes to
`_DAT_20000068` (the "region descriptor"). The `Serial =` field of the ini files has exactly these values:

| `EB [3]` / `Serial` | Table | Parts (`DEV/ARM`) |
|---|---|---|
| 0 | 0x2000016C | HC32AT0781, HC32F0653K8T7, HC32F8152, HC32F8154 (64 KB, 512 B sectors, flash at 0, option regs at 0x40000014) |
| 1, 2 | 0x20000184 | HC32F103B/C/R/V (STM32F103-like, IDCode 0x030x0410), HC32F030BC8/BR8, HC32AT3781 |
| 4 | 0x20000190 | HC32F401BXC (F4-like FLASH at 0x40023C00, OPTCR 0x40023C14, plus external SPI flash 1 MB) |
| 5 | 0x20000178 | HC32AT3781-T (128 KB at 0, 512 B sectors) |
| 6 | 0x2000019C | HC32AT4882 (0x1F0000 bytes, F4-like) |

The ini `IDCode` values (0x0305_0410 etc.) look like DBGMCU_IDCODE values that the host checks itself; the HC-LINK
never compares them **[inf]**.

### 3.2 Region descriptors (RAM, 0x68 bytes, first 7 words used) **[obs]** (from `hclink_ram.bin`)

Layout **[inf]** from use: `+0` sector size, `+4` program unit, `+8` region start, `+0xC` region end, `+0x10` target
RAM start, `+0x14` target RAM end, `+0x18` → DAPLink `program_target_t` in flash.

| Table entry | Descriptor | Sector | Unit | Region | Algorithm (`program_target_t`) | Flash controller in the blob |
|---|---|---|---|---|---|---|
| fam 0 [0] | 0x200001A8 | 0x200 | 0x80 | 0x00000000–0x00010000 | 0x0802B39C (blob 0x0802B1D0, 0x1CC B) | regs at 0x40000000 (+4/+0xC/+0x10), keys 0x45670123/0xCDEF89AB |
| fam 0 [1] | 0x20000210 | 0xF0 | 1 | 0x1FFFF800–0x1FFFF808 (options) | 0x0802B558 (0x0802B3D4) | same, option keys 0x08192A3B/0x4C5D6E7F |
| fam 5 [0] | 0x20000278 | 0x200 | 0x80 | 0x00000000–0x00020000 | 0x0802B198 (0x0802AFEC) | 0x40000000 |
| fam 5 [1] | 0x200002E0 | 0xF0 | 1 | 0x1FFFF800–0x1FFFF808 | 0x0802B700 (0x0802B590) | |
| fam 1/2 [0] | 0x20000348 | 0x400 | 0x80 | 0x08000000–0x08020000 | 0x0802B8AC (0x0802B738) | STM32F1 FPEC 0x40022000 |
| fam 1/2 [1] | 0x200003B0 | 0xF0 | 1 | 0x1FFFF800–0x1FFFF8F0 | 0x0802BAEC (0x0802B8E4) | FPEC + option bytes |
| fam 4 [0] | 0x20000418 | 0x400 | 0x100 | 0x08000000, end word 0x02040000 **[?]** | 0x0802AE70 (0x0802AD0C) | F4 FLASH 0x40023C00 |
| fam 4/6 [1] | 0x20000480 | 0xF0 | 1 | 0x1FFFD000–0x1FFFD0F0 | 0x0802AFB4 (0x0802AEA8) | F4 option keys |
| fam 4/6 [2] | 0x200004E8 | 0x400 | 0x100 | 0x00003000–0x00003400 | 0x0802ACD4 (0x0802A284, 0xA50 B, has a Verify entry) | SPI1 0x40013000, GPIOB, RCC 0x40023800 → **external SPI flash** loader **[inf]** |
| fam 6 [0] | 0x20000550 | 0x400 | 0x100 | 0x08000000–0x08200000 | 0x0802A24C (0x0802A09C) | F4 FLASH regs 0x40023C04/0C/10 |
| fam 0/1/2/5 [2] | 0x200005B8 | 0x200 | 1 | 0x1FFFF000–0x1FFFF7FF | 0x0802B8AC (F1 FPEC algorithm) | the area `ED [7]≥2` erases ("Clear ISP" **[inf]**) |

Every `program_target_t` is stock DAPLink: init, uninit, erase_chip, erase_sector, program_page, verify,
{breakpoint 0x20000001, static_base 0x20000C00, stack 0x20001000}, program_buffer 0x20000400 (0x20001000 for the
external-flash loader), algo_start 0x20000000, algo_size, algo_blob, program_buffer_size (0x10–0x400) **[obs]**.

### 3.3 How an algorithm runs on the target **[obs]** (DAPLink `swd_host`)

1. `F8` → `FUN_08029044`: VDD off, 25 ms, VDD to the stored mode; `target_set_state(1)` = `FUN_080289cc(1)`:
   SWD connect (`FUN_080285b0`), DHCSR (0xE000EDF0) ← 0xA05F0003 (retried 4×, with nRESET pulses of 2 ms in
   between), DEMCR (0xE000EDFC) ← 1 (VC_CORERESET), nRESET pulse (unless 0x20000058 is set), release, wait
   `EB [5]` + 2 ms (0x200009EF), poll DHCSR for S_HALT (≤ 100 000 reads).
2. Download the blob to algo_start (`FUN_08028e60(algo_start, blob, size)`).
3. Syscall `FUN_080284d0(sys, entry, r0, r1, r2, r3)`: write R0–R3, R9 = static_base, SP = stack, LR = breakpoint
   (the blob starts with `BE00` = BKPT at 0x20000000), PC = entry, xPSR = 0x01000000; run; wait for halt
   (`FUN_08028778`, 100 polls of DHCSR per step); then DHCSR ← 0xA05F0003. Success = R0 == 0.
   Init is called as `Init(region start, 0, 0)`.
4. Program/erase: `FUN_080290a8` copies data to program_buffer and calls ProgramPage in program_buffer_size steps,
   then verifies by reading back in 16-byte steps (draft 20). EraseSector `FUN_08028fe4`, EraseChip `FUN_08028fac`.

SWD itself is the DAPLink bit-bang on PC5 (SWCLK) / PC8 (SWDIO, PC9 = buffer direction) **[obs]** (existing notes).

---

## 4. Driver 4 (`Choice 4`): RISC-V HC32W series over UART ISP

Evidence for the family **[inf, strong]**: the standalone flow reads and writes the 8 bytes at **0x1F803F10** (OTP
window 0x1F800000–0x1F803FFF; the ini `CP_ID_ADDR` 0x1F803F24 is right next to it), downloads RAM applets to
**0x20000000** and starts them (cf. `RSICV/Burnfiles/*_0x20000000.bin`), and uses 32-bit addresses. It talks over the
header **TX/RX pins** (USART3 PB10 TX / PB11 RX, the manual's "ISP Program Pins: VDD, GND, TX, RX") **[obs]**.

### 4.1 ISP frame (host → target) **[obs]** (`FUN_0800a0d0`, `FUN_080262f2`, `FUN_08026b24`, `FUN_080203f4`)

USART3, 8N1 (`FUN_080291f0`), baud from the command (the standalone flow uses 115200 = 0x1C200).

| Offset | Size | Content |
|---|---|---|
| 0 | 4 | magic **0xA1B2C3D4**, LE on the wire: `D4 C3 B2 A1` |
| 4 | 1 | 0xEE |
| 5 | 1 | command: 0 sync, 1 write, 3 erase, 4 run, 5 read, 7 check **[inf names]** |
| 6 | 2 | sub-field: read 0x0010; write `(addr_present << 10) | (mode << 8)`; cmd 7 `count << 4`; else 0 |
| 8 | 2 | L = payload length + 4 |
| 10 | 2 | header sum: u16 byte sum of offsets 0–9 |
| 12 | 4 | payload sum: u32 byte sum. Cmds 3, 4, 5 sum L−4 bytes; **cmds 1 and 7 sum L bytes**, i.e. 4 bytes past the payload (firmware quirk; an emulator must reproduce it, a target clone must accept it) |
| 16 | L−4 | payload, LE fields |

12 + L bytes are sent (the sync frame sends only the first 12). Payloads: erase `addr32, n32`; run `addr32`; read
`addr32, (n >> 2) as u16`; write `[addr32 if bit 10] data`; cmd 7 `addr32, u16`.

**Reply:** wait ≤ 100 ticks (≈ 1 s) for 12 bytes (read: 16 + n), then accept if **rx[0] == 0xD4 and rx[5] == 0**.
Read data starts at rx[16]. RX is interrupt driven (IRQ39 `0x08022790`, ring at 0x20002F70).

**Sync** (`FUN_0800cb94(baud)`): USART3 at baud, RX interrupt on, PC9 = 1 / PC8 input; up to 5 tries of: VDD off,
VDD 3.3 V, 100 ms, send the 12-byte sync header, wait 1 s. So the target's ROM loader must answer on the UART soon
after power-up **[inf]**.

Standalone writes (`FUN_08025fd0`): header plus address in one burst, then the data in 32-byte UART writes. The
address is sent only for the first chunk of each 1 KB block (bit 10). Mode 0 = target RAM, header byte
0x200045E3 for flash, 2 for the 0x1F803F10 OTP words **[obs]**, mode semantics **[?]**.

**Applet protocol** (`FUN_0801a404`, after `run 0x20000000`): host
`55 AA 0B 23 10 mode a0 a1 a2 a3 s0 s1 s2 s3 x` (x = XOR of bytes 2–13, LE address and size), reply within 500 ticks
`55 AA len A3 10 status … x`. For len 0x12, status r[5] = 0 and the u16 at r[19..20] must equal the expected
checksum **[obs]**.

### 4.2 USB commands (`FUN_0801a550`, switches on p[0]) **[obs]**

A = **big-endian** u32 p[1..4], n = p[5]. Status replies `03` ok / `04` error.

| Cmd | Request | Action | Reply |
|---|---|---|---|
| `10` | `10 b0 b1 b2 b3` | sync at baud = p[1..4] **LE** | `03` / `04` |
| `11` | `11 A n` | erase (ISP 3, payload A, n) | `03` / `04` |
| `12` | `12 A n m d…` (data from p[7]) | write n bytes, mode m (ISP 1 with address) | `03` / `04` |
| `13` | `13 A n` | read n bytes (ISP 5) | success: **raw data from r[0]**; failure `04` |
| `14` | `14 A` | run at A (ISP 4) | `03` / `04` |
| `15` | `15 A x x c` | ISP 7 with payload A + u16 = **r[5] << 8 | r[6]** of the previous reply (stale IN buffer), sub-field c << 4 | `03` / `04` |
| `31` | `31 b0 b1 b2 b3` | UART bridge on (length = p[63], §5.3) | `03` |
| `32`, `2STOP` | — | bridge off | `03` |
| `70` | `70 v` | VDD: 0 off, 1 3.3 V, 2 5 V, else off | `03` |
| `E4` | — | — | `03` |
| `E8` | — | USB disconnect + SystemReset | none |
| `F4` | `F4 A n` | NOR read | raw data from r[0] |
| `F6` | `F6 A n d…` (data from p[6]) | NOR write | `03` |
| `FE` | — | **NOR chip erase** (SPI 0x60), then **0x04 → NOR 0x7FFFF** | `03` |

### 4.3 Standalone flow (slot 2 `FUN_0801a83c`, button) **[obs]** structure

Slot 1 (`0x0801a29c`) reads the 1 KB header at NOR 0x000. Per button press: LED off, run counter++, sync at 115200.
Read 32 bytes at a header address until byte 0 matches (chip check, 5 tries). Optionally program and verify one
block. If the 8 bytes at 0x1F803F10 are blank (FF), write a serial number from 0x200007D4 and verify. Optional erase.
Program the image from **NOR 0x30000** in 1 KB chunks (each chunk's CRC16 is checked against a table at 0x20003DCC
first). Load applets from **NOR 0x28000** and **0x2C000** to 0x20000000, run them, check the checksum through the
applet. Finally advance the serial number. Errors → red LED, return codes 1–7.

---

## 5. Common items for an emulator

### 5.1 Driver table slots, all seven drivers **[obs]**

| Slot | Offset | Caller | Behaviour |
|---|---|---|---|
| 0 | +0x00 | none found (no load at this offset via 0x20000044 or 0x2000003C+8) | `return 0` in all drivers |
| 1 | +0x04 | `main` once at power-on (`0x08027180`), for the driver chosen by **NOR byte 0x7FFFF** (`0x080270d6` → `FUN_08007200`) | init: load the offline-image header, set the LED |
| 2 | +0x08 | `main` loop, every pass after `FUN_080070f8` samples the button (`0x08027188`) | poll: standalone programming if the button flag 0x200007BB (or a host trigger) is set |
| 3 | +0x0C | `FUN_080234e0`, every online packet: `slot3(p[1], 0x200053CC)` | command handler (drivers 0/1/4 use p[0]; driver 2 uses p[1], draft 20) |
| 4 | +0x10 | none found | `bx lr`, except driver 4: `FUN_08010f10(2)` (`0x0801a27c`) |

| Drv | Slot 1 | Slot 2 | Slot 3 |
|---|---|---|---|
| 0 | `FUN_0801b718` (NOR 0x18000 header) | `FUN_08012558` + `FUN_08012ac8` | `FUN_08020e24` |
| 1 | `FUN_08018e0c` | `FUN_08013940` | `FUN_08019d40` |
| 2 | `FUN_08005e68` (NOR 0x000 header, draft 20 §5) | `0x08005d28` | `FUN_08006050` |
| 3 | `FUN_08012260` | `FUN_08016818` | `FUN_0801741c` |
| 4 | `0x0801a29c` (NOR 0x000, 1 KB) | `FUN_0801a83c` | `FUN_0801a550` |
| 5 | `0x08015dd8` (calls `FUN_08012260`) | `FUN_08014584` | `FUN_08015548` |
| 6 | `0x08009926` (calls `FUN_08018e0c`, `FUN_08006868`) | `FUN_08008d04` | `FUN_08009290` |

`Choice n` only changes the pointer. It does not call slot 1, so a new driver's offline header is loaded only at the
next power-on **[obs]**. `main` also reads 512 bytes at NOR 0x1000 into 0x200051CC at boot **[obs]** (use **[?]**).

### 5.2 CMSIS-DAP side (offline mode) **[obs]**

`FUN_08007a70` = DAP_ProcessCommand. It handles 0x00–0x06, 0x08–0x0A and 0x10–0x16; any other ID below 0x80 → `FF`.
The vendor range (`FUN_08007b4c`) is **stock DAPLink**: 0x80 unique-ID string, 0x81/0x82 UART line coding get/set,
0x83 UART read, 0x84 UART write, 0x88 USB test mode, 0x89 reset target if no auto-reset, 0x8A/0x8B/0x8C MSD
open/close/write. 0x85–0x87 and 0x8D–0x9F only echo the ID. **There are no Holychip DAP vendor commands.**

### 5.3 UART bridge (drivers 0, 2, 4) **[obs]**

- On: USART3 init (8N1, RXNE + IDLE interrupts, `FUN_080291f0`), baud = u32 LE from the command, PC9 = 1 / PC8
  input (SWDIO pin released), flag 0x200006EC = 1 (`31`) or 2 (`33`, driver 0 only).
- While on, every OUT report that is not `2STOP` goes to the UART: flag 1 → p[63] bytes from p[0] (driver 0 waits
  50 µs first, `FUN_08020448`; driver 4 `FUN_080203f4`). Flag 2 → all 64 bytes. Driver 2 checks `2STOP` at p[1..5]
  instead (draft 20).
- UART → USB (IRQ39): bytes collect at 0x20002F70. After 64 bytes or a line-IDLE interrupt, a full 64-byte IN report
  is sent (`FUN_080253be`). There is no length byte; the buffer is zeroed after each send, so short reads are
  zero-padded **[obs]** (zeroing) / **[inf]** (host must cope).
- Off: `32` or `2STOP` → USART disabled, PC9 = 0, PC8 output, `03`.

### 5.4 LEDs, button, USB, reset **[obs]**

- `FUN_08010f10(n)`: PA9 and PA10 are first both set to input (off). Then n = 1 → PA10 output, 2 → PA9, 3 → both,
  0 → off. With the known wiring (PA9 green, PA10 red, active low): 1 = red, 2 = green. Every call also writes
  GPIOB BRR = 0x200 (PB9 low), a side effect on the VDD mode-B feedback pin.
- Power-on: 5 ms, then red/green alternate 3 × (50 ms + 50 ms), then slot 1 (green = valid offline image, red =
  none/invalid). Standalone runs: LED off while running, red on error **[obs]**, green on success **[inf]**.
- Button **PA0**, active low, 10 ms debounce (`FUN_08010dec`), sampled every main-loop pass into 0x200007BB. The
  manual: hold it while plugging in USB to stay in the bootloader. No buzzer code was found in LINK **[?]** (the
  manual's buzzer is the HC-Programmer box's).
- **PC10 = USB D+ pull-up switch**: high = disconnected (set early in `main`), `FUN_08022cc4(1)` → low = connected
  **[inf]**.
- Reset: §1.1. `Update` additionally programs the flag word at 0x08026750 first.

### 5.5 Timeouts **[obs]**

| What | Limit |
|---|---|
| driver 0 connect | cmd `71` p[3] ticks (10 ms) |
| driver 0 STATUS polls | cmd `71` p[5..6] |
| driver 4 ISP reply | 100 ticks (≈ 1 s); sync 5 tries; applet reply 500 ticks |
| driver 2 algorithm call | 100 DHCSR polls per wait, connect 100 000 polls |
| driver 1 program pulse | try × (param[2]+1) × 5 µs, ≤ 3 (+3) tries |

### 5.6 NOR map known so far **[obs]**

0x00000 header (drivers 2 and 4) · 0x01000 512-byte config read by `main` · 0x08000–0x0FFFC record logs and
0x10000–0x17FF0 serial records of the driver-2 image (draft 20) · 0x18000 driver-0 header, 0x181BE driver-0 clock byte · 0x1A000/0x1C000/0x1E000/0x20000 driver-0 segments ·
0x28000, 0x2C000 driver-4 RAM applets · 0x30000 driver-4 image · **0x7FFFF power-on driver index** (written
`00` by driver 0 `12`@0x18000, `01` by driver 1 `12`@0, `02` by driver 2 `FE`, `04` by driver 4 `FE`).

---

## Open questions

1. Driver 1 vs 3/5/6: which OTP/MTP parts use which driver (the host's `Choice` byte per part); the NOR header
   layout of driver 1 and its calibration algorithm (`FUN_08006928`, `FUN_08006c68`).
2. Driver 4: the meaning of ISP commands 4 and 7 and of the write "mode" byte. Confirm the RISC-V attribution on an
   HC32W target. Explain the stale r[5..6] operand of USB `15`.
3. Driver 2 region-descriptor words 1 and 0x1C+ (unit 0x80/0x100/1, 0xF0 "sector" for option areas). The
   fam-4 region end 0x02040000. The 0x3000–0x3400 window of the external-flash loader.
4. ADC channel 9 measurement of driver 0 `70`/`73`: 0x2000081E is never written by visible code
   (`FUN_0802244c` stores to 0x20000716).
5. PA6 (low during driver-0 JTAG connect, high during driver-1 calibration): which header pin it reaches.
6. Measure the JTAG-mode TCK rate for a given cmd-`71` delay byte. Check whether IR 0xB register 0x85 really is
   the PC.
