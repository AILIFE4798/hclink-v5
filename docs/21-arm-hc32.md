# HC-LINK V5 — driver 2: HC32 (ARM Cortex-M) via SWD and DAPLink flash algorithms

Tags: **[obs]** firmware code/data, RAM dump or host code · **[inf]** inferred · **[?]** unknown.
Host-side view: [10-host-protocol.md](10-host-protocol.md) §5. NOR store and offline programming:
[50-common.md](50-common.md) §5.

## 1. Selection and framing

- `Choice` + `02`; HC-Programmer uses it for its ARM series (HC32F0/F1/AT/F8/F4) **[obs]** (host 0x48ce20).
- Handler `FUN_08006050`, called as `slot3(p[1], p)`; it **switches on p[1]** and never reads p[0] **[obs]**.
  HC-Programmer puts `F2` in p[0] and `FF` in p[2] for most commands, `00` in p[0] for `70`/`31`/`32` **[obs]**.
- **Request layout:** p[0] ignored · **p[1] command** · p[2] sub-argument (host: `FF`) · **p[3..6] 32-bit address,
  big-endian** (p[3] = MSB) · p[7] length or mode · p[8..] data. Exceptions noted per command.
- **Reply:** 64-byte IN report. Status-only replies (`FUN_0801b914`): **`24` (`$`) = OK** (green LED on),
  **`42` (`B`) = error** (red LED on) **[obs]**.

### 1.1 Pre-dispatch states **[obs]**
- **UART bridge on** (0x200006EC ≠ 0): every report whose p[1..5] is not `"2STOP"` goes to USART3 whole, starting at
  p[0], length p[63] (`FUN_080203f4`).
- **1 KB streaming** (0x200009E0 = 1 or 2, set by `F6`/`ED`): the report is raw data; 64 bytes are appended to
  0x200035CC and `24` is replied. After 16 reports (1024 bytes): mode 1 writes the buffer to the **NOR** at the
  latched address (`FUN_0801bfa0`), mode 2 programs it into the **target** through the flash algorithm
  (`FUN_080290a8`); reply `24` (or `42`). Streaming then ends and the address is **not** advanced: send one
  `F6`/`ED` per 1 KB block.

## 2. Command table **[obs]**

Host names in the last column are the CommunicationUtility.dll exports ([10-host-protocol.md](10-host-protocol.md) §5).

| p[1] | Request | Effect | Reply | Host |
|---|---|---|---|---|
| `00` | — | counter 0x200009E2++ | `24` | `Hand` |
| `31` | p[2..5] = baud, u32 **LE** | UART bridge on: PC9 = 1, PC8 input, USART3 (PB10/PB11) init | `24` | UART on |
| `32` | — | bridge off: PC9 = 0, PC8 output | `24` | UART off |
| `70` | p[2] = 1 → VDD 3.3 V, else VDD off | target power | `24` | pack +0x90 |
| `E3` | — | nothing | **none** | pack +0x48 (expects 64 B) **[?]** |
| `E4`, `EF` | — | ping | `24` + rest of the request echoed | `E4`: pack +0x2c **[?]** |
| `E5` | — | — | 12-byte STM32 UID | |
| `E6` | p[3] → 0x200009E1; p[4..19] → 16 bytes at 0x20008448 | key set-up: bytes 1..7 −= 0x55, 8..15 += 0x56 | **two** reports: `24`, then the UID | |
| `E7` | p[3] = n | n = 0/4: VDD off, SCK/SDA low; n = 1/2: call `(*(0x2000004C)+8)()` (table set by the offline-image loader); n = 3: lines low, VDD off, 25 ms, VDD back to the stored mode | `24` | pack +0x8c (host checks for `03` **[?]**) |
| `E8` | — | `NVIC_SystemReset` (no update marker → the application restarts) | none | `OtherCmd` |
| `E9` | — | — | request echoed | `CheckVersion` |
| `EA` | — | algorithm uninit: `target_set_state(2)`, `(7)`; 0x20000064 = 0 | `24` | `UnInitMCU` |
| `EB` | p[3] family, p[4] variant, p[5] c, p[6] d | choose the flash-algorithm table (§3); 0x200009EF = c + 2 (ms reset wait), 0x200009D8 = d | `24` | `ConfigureAlgorithm` |
| `EC` | p[3] = 0 → 3.3 V, 1 → 5 V, 2 → off, other → 3.3 V | target power (stored in 0x200009ED) | `24` | `ConfigureVdd` |
| `ED` | p[7] = 0 | start streaming mode 2 at the latched address | `24` | |
| `ED` | p[7] = 1, p[3..6] address | program the 1 KB buffer into the target there | `24` | |
| `ED` | p[7] ≥ 2 | EraseSector 0x1FFFF000, …100, …, …600 ("clear ISP/info area" **[inf]**) | `24` | |
| `EE`, `F0`–`F3`, `F5`, `FB` | — | ignored | none | |
| `F4` | p[3..6] address | read 64 bytes from the **NOR** (`FUN_0801bce8`) | 64 raw bytes | `ReadFlash` |
| `F6` | p[3..6] address, p[7] mode 1 = NOR, 2 = target | latch address, start 1 KB streaming (§1.1) | `24` | `WriteFlash` (01) / `WriteCode` (02) |
| `F7` | p[3..6] address | read 64 bytes of **target** memory over SWD (`FUN_080288c0`, 1 KB TAR wrapping) | 64 raw bytes, or `42` | `ReadCode` / `ReadOption` |
| `F8` | — | algorithm init (§4) | `24` / `42` | `InitMCU` (host timeout 3000 ms) |
| `F9` | p[3] = 1 → green LED; 0 → red LED + `FUN_08009b72(0xff)` **[?]** | status indication | `24` | |
| `FA` | — | counter 0x200009E2-- | `24` | |
| `FC` | p[3..6] address | algorithm EraseSector(address) | `24` / `42` | `EraseMcu(addr, 0)` |
| `FD` | — | algorithm EraseChip, then re-init if `*(algo+0x1c)` | `24` / `42` | `EraseMcu(addr, ≠0)` |
| `FE` | — | **NOR chip erase** (SPI 0x60), then `02` → NOR 0x7FFFF (power-on driver = 2) | `24` | `EraseFlash` |
| `FF` | p[3..6] address, p[7] n, p[8..] data | program n bytes through the algorithm (`FUN_080290a8`, verified in 16-byte steps) | `24` / `42` | `WriteOption` (n = 0x10) |

Danger list: `E8` reboots; `EC`/`70`/`E7` switch power; `FE` erases the offline store; `FC`/`FD`/`FF`/`ED` change
the target.

## 3. Flash-algorithm tables

`EB` p[3] (= the `[MCU] Serial` value of `DEV/ARM/<part>.ini`) selects one of five 3-entry tables in initialised RAM;
p[4] (0..2) picks the entry, stored in 0x20000068 (the region descriptor) **[obs]**:

| `EB` p[3] / `Serial` | Table | Parts (`DEV/ARM`) |
|---|---|---|
| 0 | 0x2000016C | HC32AT0781, HC32F0653K8T7, HC32F8152, HC32F8154 (64 KB at 0, 512 B sectors, option regs at 0x40000014) |
| 1, 2 | 0x20000184 | HC32F103B/C/R/V (STM32F103-like, IDCode 0x030x0410), HC32F030BC8/BR8, HC32AT3781 |
| 4 | 0x20000190 | HC32F401BXC (F4-like FLASH at 0x40023C00, OPTCR 0x40023C14, plus 1 MB external SPI flash) |
| 5 | 0x20000178 | HC32AT3781-T (128 KB at 0, 512 B sectors) |
| 6 | 0x2000019C | HC32AT4882 (0x1F0000 bytes, F4-like) |

The `.ini` `IDCode` (DBGMCU_IDCODE-like, e.g. 0x03050410) is checked by the host, never by the HC-LINK **[inf]**.

### 3.1 Region descriptors (RAM, first 7 words used) **[obs]** values / **[inf]** field names

Layout: `+0` sector size, `+4` program unit, `+8` region start, `+0xC` region end, `+0x10` target RAM start,
`+0x14` target RAM end, `+0x18` → DAPLink `program_target_t` in flash.

| Entry | Descriptor | Sector | Unit | Region | Algorithm (blob) | Flash controller |
|---|---|---|---|---|---|---|
| fam 0 [0] | 0x200001A8 | 0x200 | 0x80 | 0x00000000–0x00010000 | 0x0802B39C (0x0802B1D0, 0x1CC B) | regs at 0x40000000 (+4/+0xC/+0x10), keys 0x45670123 / 0xCDEF89AB |
| fam 0 [1] | 0x20000210 | 0xF0 | 1 | 0x1FFFF800–0x1FFFF808 (options) | 0x0802B558 (0x0802B3D4) | same, option keys 0x08192A3B / 0x4C5D6E7F |
| fam 5 [0] | 0x20000278 | 0x200 | 0x80 | 0x00000000–0x00020000 | 0x0802B198 (0x0802AFEC) | 0x40000000 |
| fam 5 [1] | 0x200002E0 | 0xF0 | 1 | 0x1FFFF800–0x1FFFF808 | 0x0802B700 (0x0802B590) | |
| fam 1/2 [0] | 0x20000348 | 0x400 | 0x80 | 0x08000000–0x08020000 | 0x0802B8AC (0x0802B738) | STM32F1 FPEC 0x40022000 |
| fam 1/2 [1] | 0x200003B0 | 0xF0 | 1 | 0x1FFFF800–0x1FFFF8F0 | 0x0802BAEC (0x0802B8E4) | FPEC + option bytes |
| fam 4 [0] | 0x20000418 | 0x400 | 0x100 | 0x08000000, end word 0x02040000 **[?]** | 0x0802AE70 (0x0802AD0C) | F4 FLASH 0x40023C00 |
| fam 4/6 [1] | 0x20000480 | 0xF0 | 1 | 0x1FFFD000–0x1FFFD0F0 | 0x0802AFB4 (0x0802AEA8) | F4 option keys |
| fam 4/6 [2] | 0x200004E8 | 0x400 | 0x100 | 0x00003000–0x00003400 | 0x0802ACD4 (0x0802A284, 0xA50 B, has Verify) | SPI1 0x40013000, GPIOB, RCC 0x40023800 → **external SPI flash** loader **[inf]** |
| fam 6 [0] | 0x20000550 | 0x400 | 0x100 | 0x08000000–0x08200000 | 0x0802A24C (0x0802A09C) | F4 FLASH regs 0x40023C04/0C/10 |
| fam 0/1/2/5 [2] | 0x200005B8 | 0x200 | 1 | 0x1FFFF000–0x1FFFF7FF | 0x0802B8AC (F1 FPEC) | the area `ED` p[7] ≥ 2 erases |

So `EB` p[4] = **0 main flash, 1 option bytes, 2 info/ISP area (fam 0/1/2/5) or external SPI flash (fam 4/6)**
**[inf]**. HC-Programmer passes mode 2 for "external SPI flash read" **[obs]** (host 0x431590).

Every `program_target_t` is stock DAPLink: init, uninit, erase_chip, erase_sector, program_page, verify,
{breakpoint 0x20000001, static_base 0x20000C00, stack 0x20001000}, program_buffer 0x20000400 (0x20001000 for the
external-flash loader), algo_start 0x20000000, algo_size, algo_blob, program_buffer_size (0x10–0x400) **[obs]**.
The IWDG register accesses at 0x0802A0xx–0x0802BBxx are inside these target-side blobs, not HC-LINK code **[obs]**.

## 4. How an algorithm runs on the target **[obs]** (DAPLink `swd_host`)

1. `F8` → `FUN_08029044`: VDD off, 25 ms, VDD to the stored mode (`EC`); `target_set_state(1)`: SWD connect
   (`FUN_080285b0`), DHCSR (0xE000EDF0) ← 0xA05F0003 (4 tries, 2 ms nRESET pulses between), DEMCR (0xE000EDFC) ← 1
   (VC_CORERESET), nRESET pulse (unless 0x20000058 is set), release, wait `EB` p[5] + 2 ms, poll DHCSR.S_HALT
   (≤ 100 000 reads).
2. Download the blob to algo_start (`FUN_08028e60`).
3. Call `FUN_080284d0(sys, entry, r0, r1, r2, r3)`: write R0–R3, R9 = static_base, SP = stack, LR = breakpoint (the
   blob starts with `BE00` = BKPT at 0x20000000), PC = entry, xPSR = 0x01000000; run; wait for halt (100 DHCSR polls
   per step); DHCSR ← 0xA05F0003. Success = R0 == 0. Init is called as `Init(region start, 0, 0)`.
4. Program/erase: `FUN_080290a8` copies data to program_buffer, calls ProgramPage per program_buffer_size, then
   verifies by reading back in 16-byte steps; EraseSector `FUN_08028fe4`, EraseChip `FUN_08028fac`.

SWD is DAPLink's bit-bang on **PC5 = SWCLK (P2 TCK)**, **PC8 = SWDIO (P2 TDO)**, PC9 = buffer direction, PB2 =
nRESET (P2 RST, push-pull) ([01-hardware.md](01-hardware.md) §3).

## 5. Option and info areas

| Family | Option bytes | Info / ISP area | Notes |
|---|---|---|---|
| 0, 5 (HC32F0xx/AT0781/F815x, AT3781-T) | 0x1FFFF800–0x1FFFF808 | 0x1FFFF000–0x1FFFF7FF | controller at 0x40000000, option regs at 0x40000014 |
| 1, 2 (HC32F103/F030) | 0x1FFFF800–0x1FFFF8F0 (STM32F1 layout: `ReadProtection = 0xA5`, Data0/1, WRP0..3) | 0x1FFFF000–0x1FFFF7FF | `.ini [ROOL]` 0x1FFFF880, 8 bytes = UID/extra area |
| 4, 6 (HC32F401/AT4882) | 0x1FFFD000–0x1FFFD0F0 | — | F4-type OPTCR; fam 4 also external SPI flash |

The host writes options with `FF` (16 bytes) after `EB fam 1`, and reads them with `F7` **[obs]** (host).

## 6. Sequences

Typical host operation **[obs]** (host 0x432830, 0x431970): `EB fam var c d` → `F8` → `F7`/`F6 …02`+16 data
reports/`FC`/`FD`/`FF` → `EA`.

Offline image (button programming): `FE` (erase NOR, driver index 2) → `F6 addr 01` + 16 data reports per KB →
`F4` read-back. Header layout at NOR 0x0000 (fields 0x18 family, 0x1E VDD mode, 0x60/0x63 = `EB` p[5]/p[6], …):
[50-common.md](50-common.md) §5.3.

## 7. Recipes

- **Emulating driver 2:** implement §2 with `$`/`B` status replies and the streaming state machine (§1.1). The
  target side can be any SWD host: run the same DAPLink algorithms (§3, blobs extractable from your own firmware
  dump) or your own flash routines for the controllers listed.
- **Programming HC32 parts directly:** these are ordinary Cortex-M parts with STM32F1-/F4-style flash controllers.
  Any CMSIS-DAP/SWD tool works, including the HC-LINK itself in offline (CMSIS-DAP) mode
  ([02-usb-transport.md](02-usb-transport.md) §2); you need a flash algorithm for the part (register addresses and
  keys above).

## Evidence
- p[1] dispatch: slot 3 0x08005e5c passes r0 (= p[1]) straight to `FUN_08006050`.
- `EB` tables and descriptors: `re/hclink_ram.bin` at 0x2000016C…0x200005B8; `Serial` values from all `DEV/ARM/*.ini`.
- `E8` at 0x080063c2 → 0x0800645e: FAULTMASK, DSB, AIRCR = 0x05FA0004; no marker write, no explicit USB disconnect.
- `FC`/`FD`: host `(flag != 0) - 4` (CommunicationUtility 0x100020c0) → `FC` sector, `FD` chip, matching the
  firmware's EraseSector / EraseChip calls.
