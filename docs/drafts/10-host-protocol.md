> Superseded by docs/10-host-protocol.md; kept as evidence trail.

# HC-LINK V5 — host side (HC-Programmer V1.0.5.9) protocol

Static analysis of the vendor PC software plus the three usbmon captures. Goal: enough detail to
write a host that talks to a stock HC-LINK, or to build an HC-LINK-compatible programmer that
HC-Programmer accepts. Nothing vendor-made was executed.

Tags: **[obs]** seen in code or capture · **[inf]** inferred · **[?]** unknown.
Addresses are HC-Programmer.exe VAs (image base 0x400000) unless prefixed with a DLL name.
Capture references are `sessionN:<line>` (1-based JSONL line numbers).

Analysis artefacts (all in this repo):

| Path | What |
|---|---|
| `re/host_pseudo_exe/functions/0x*.c` | Ghidra 12.1.4 pseudocode, HC-Programmer.exe 0x401000–0x4fffff (3754 functions) |
| `re/host_pseudo_commutil/`, `re/host_pseudo_encryption/` | same for CommunicationUtility.dll / Encryption.dll (0x10001000–0x10012000) |
| `re/flash_ini/*.ini` | **decrypted** `DEV/FLASH/*.dll` (113 files, plain GB18030 INI) |
| `tools/re/capdump.py` | capture → OUT/IN transcript |
| `tools/re/vtables.py` | MSVC RTTI vtable lister (how the class map below was obtained) |
| `tools/re/wsref.py` | annotate an objdump listing with the UTF-16 strings it references |
| `tools/re/hcdecrypt.py` | decrypt `DEV/FLASH/*.dll` (algorithm + key in §9.4) |
| `tools/re/pc.sh` | print pseudocode bodies by address |

---

## 1. Software structure

- HC-Programmer.exe (MFC, PE32) holds all protocol logic; it imports only `_HidWrite@12` /
  `_HidRead@12` plus the ARM helpers from CommunicationUtility.dll, and `_PDecryptFile@8` from
  Encryption.dll **[obs]** (import table).
- CommunicationUtility.dll = thin hidapi wrapper (`hid_open`, `hid_write`, `hid_read_timeout`) plus 17
  exported "PM/ARM" commands that all use the `F2 <cmd> FF …` frame (§6) **[obs]**.
- One *burner* class and one *USB-pack* class per family **[obs]** (RTTI names, `tools/re/vtables.py`):

| Family (Mcu.ini `[SERIES]`) | Burner class / vtable | Pack class / vtable | burner+0x18 (= Choice) |
|---|---|---|---|
| FLASH (HC88/HC89/HC8x/SQ8F, 8051) | `CFlashBurner` 0x68b404 | `CFlashUsbPack` 0x68b370 | 0 (ctor 0x43a520) |
| OTP (HC15/HC16/HC18P/SQ) | `COtpBurner` 0x68d7d8 | `COtpUsbPack` 0x68c8ec | 1 (ctor 0x4601c0) |
| ARM (HC32F0/F1/AT/F8/F4) | `CArmBurner` 0x687500 | `CArmUsbPack` 0x687458 | 2 (ctor 0x42c4b0) |
| MTP (HC18M/HC18E) | `CMtpBurner` 0x68c9a8 | `COtpMtpUsbPack` 0x68c830 | 3 (0x43a180) |
| RISC-V (HC32W) | `CRsicvBurner` 0x68ec94 | `CRsicvUsbPack` 0x695cc4 | 4 (ctor 0x46dd10) |

  All pack classes share the base slots of the ARM pack (0x4ad810…0x4ae860); the table of slots is in §3.

## 2. Transport

- Device found with `hid_enumerate`/`hid_open(vid, pid, serial)` **[obs]** (CommunicationUtility
  0x10002960, 0x100029e0). VID:PID: **0d29:0204 when the product string/type is "LINK"**,
  **0d28:0204 when it is "PM"** (the HC-PM offline programmer) **[obs]** 0x437d00.
- Every OUT report is written as 65 bytes: report ID `00` + 64 payload bytes, zero-filled **[obs]**
  (all writers memset to 0). On the wire this is a 64-byte interrupt OUT transfer **[obs]** captures.
- Reads are `hid_read_timeout(dev, buf, n, timeout_ms)`; success only if exactly `n` bytes came back
  **[obs]** 0x10002b40. HC-Programmer often asks for 1, 2, 0x20, 0x21 or 0x40 bytes: hidapi returns the
  first *n* bytes of the next 64-byte IN report — **every request produces exactly one IN report**,
  except where noted (cmd 0x84). Write timeouts are passed but hidapi on Windows ignores them **[inf]**.
- Retry style: "write once, then read up to *k* times with 2000 ms timeout each" (k = 4, 20, 100, 500,
  10000 depending on the command; listed per command) **[obs]**. A device that is still busy simply
  must not answer until done.
- Success byte (byte 0 of the IN report) differs per family **[obs]**:
  ASCII commands `03`; FLASH/LINK binary `03`; ARM (`F2` frame) `24` (`'$'`); OTP/MTP pack `01`;
  RISC-V `03`; bootloader `00`.

## 3. Session start and driver selection

### 3.1 Sequence (all families) **[obs]** 0x437d00, 0x48ce20, captures

1. Open 0d29:0204 by serial (0d28:0204 for PM).
2. `GetVersion` → reply is an ASCII string (`LINK V1.0.0.14`). Pack slot +0x88 (0x4ae2d0 / 0x4b6c80):
   OUT `"GetVersion"`, IN 64 bytes, string copied up to NUL. Timeout 1000 ms.
3. Version check (0x48ce20): if the string contains neither `"PM"` nor `"LINK"`, it reads
   `GetIapVersion` (boot slot +0x4c → bootloader cmd `05`) and, if that contains `"LINK_IAP"` or
   `"PM_IAP"`, shows "请将下位机退出固件更新状态" (device is in its bootloader). If `CheckFmVer=1`
   (setting.ini), the string must equal one entry of `LinkVer` (LINK) or `FmVer` (PM) — setting.ini has
   `LinkVer = LINK V1.0.0.14,LINK V1.S.0.8`, `FmVer = PM V1.0.0.13` — else
   "固件版本不匹配，请更新固件。当前固件：%s" and the session stops.
4. `Choice` + 1 byte *n* (pack +0x74 = 0x4ae570): OUT `43 68 6f 69 63 65 nn 00…`, IN timeout 10000 ms,
   success if IN[0] = `03`. The device answers `03 68 6f 69 63 65` (only byte 0 overwritten)
   session2:6–8.
5. `OnLine` (pack +0x78 = 0x4ae490): OUT `"OnLine"`, IN timeout 4000 ms, success if IN[0] = `03`
   (device answers `03 01` or `03`) session2:10–12.
6. Family-specific connect (§4–§8) … operation … power-down.
7. `OffLine` (pack +0x7c = 0x4ae500): OUT `"OffLine"`, IN 4000 ms, `03`.

Other ASCII commands the software can send: `GetUid` (pack +0x80/+0x84 = 0x4ae5e0/0x4ae760; first 12
reply bytes shown as `U_ID: %02X…`), `GetIapVersion`, `Update` (firmware update, §8) and
**`GatFlash`** (pack +0xa0 = 0x4ae6e0, ARM only, reply 64 bytes) **[obs]** — `GatFlash` is not in the
firmware notes' command list **[?]** (likely the external-flash/offline-image info of the HC-LINK).

### 3.2 Choice value **[obs]** 0x48ce20 (`cVar3 = (char)burner[6]`), ctors above, 0x451a07, 0x46102d

| Choice n | Selected when | Firmware driver (cross-check) |
|---|---|---|
| 0 | FLASH series (all HC88/HC89/HC8x/SQ8F chips) | driver 0 = two-wire 8051 (coordinator: cmds 0x80–0x9D) — **agrees** |
| 1 | OTP series | driver 1 |
| 2 | ARM series | driver 2 (coordinator: ARM HC32 path) — **agrees** |
| 3 | MTP series | driver 3 |
| 4 | RISC-V series | driver 4 |
| 5 | MTP chip whose `.dev` has `[SpecialChips] ishc18m003a = 1` (burner byte +0x22828) | driver 5 |
| 6 | OTP chip whose `.dev` has `[SpecialChips] isHc18p123b1 = 1` (burner byte +0x219c8) | driver 6 |

Chips with the flags: MTP HC18E8136/9120/9130, HC18M003A, 0341, 301F/302F/303F, 5830A, 5831B, 584xA, 8130,
9130, 9229, 9230; OTP HC18P023B1, HC18P123B1 **[obs]** (grep of DEV/*/CH_DEV).
Mcu.ini `TYPE` (sub-series index) is **not** sent in `Choice` **[obs]**; within FLASH the protocol
variant comes from the decrypted chip INI (§4.2).

Cross-check note for the firmware side: the FLASH host puts the **command in byte 0** (`30 01`,
`71 …`, `90 …`, `70 03`, `88 …`), while ARM puts a prefix in byte 0 and the command in byte 1
(`F2 F8 FF`, `00 70 nn`, `00 31 …`) **[obs]**. If every driver is called as `handler(packet[1],
packet)`, driver 0 must switch on `packet[0]` internally (or 0x30/0x70/0x71 are handled before the
driver, since they are outside 0x80–0x9D yet answered `03` in session2) **[inf]**.

## 4. FLASH family (8051 HC88/HC89…, Choice 0) — LINK path

All commands below: OUT payload as listed (rest zero), reply byte 0 = `03` on success.
"poll k" = up to k reads of the stated length with 2000 ms timeout each.
Helpers are free functions in 0x4b1620–0x4b2ae0, called only from `CFlashBurner` **[obs]**.

### 4.1 Command catalogue

| Cmd | OUT payload | IN | Meaning / caller |
|---|---|---|---|
| `30` | `30 m` — m = chip-INI `COMMU_TYPE INIT_VALUE` (block +0x01): `01` = SWD (two-wire), `00` = JTAG | 1 B, poll 20 | set interface; error text "SWD set fail!" / "JTAG set fail!" (0x4474f0) **[obs]** |
| `71` | `71 A_lo A_hi B_lo B_hi C_lo C_hi D E F G` | 1 B, poll 20 | power/timing set-up (0x4b1da0). A = block+0x1be (`JTAGTckTime`), B = +0x1bf (`PORTime`), C = +0x1c0 (`DACKMaxCount`); D..G per call (below) **[obs]** |
| `70` | `70 n` | 1 B, poll 20 | target power / end of session (0x4b1e80) **[obs]**; n meaning **[inf]** below |
| `90` | `90 id0 id1 id2 id3 w_lo w_hi b0 b1 b2 b3 b4 b5 mode pdt` | 1 B, poll **500** | chip entry + ID check (0x4474f0). id = block+0x24..0x27 (`JTAGForCHIP_ID0..3`), w = u16 block+0x28, b = block+0x2a..0x2f, mode/pdt below **[obs]** |
| `98` | `98 04 i0 i1 i2 i3 i4 i5 i6 i7 i8 i9 i10 i11` | 1 B, poll 20 | execute 4 three-byte 8051 instructions on the target (0x4b1cb0), each sent **byte-reversed** **[obs]**/**[inf]** decode |
| `98` | `98 02 x0 x1 x2 x3 x4 x5` | 2 B `03 r`, poll 100 | "MCU RunInstruct" (0x4b2030): 2 instructions / 6 bytes, r = result **[obs]** |
| `81` | `81 aL aH 01 v` | 1 B, poll 10 | write 1 byte v to target address a ("MemoryWriteData[0x%04x:0x%02x]", 0x4b2230); used on SFR 0x94/0x95 **[obs]** |
| `88` | `88 s0 94 d0 95 aL aH 01 88` | 1 B, poll 10 | sector/mass erase (0x4b2170): write s0→SFR 0x94, d0→SFR 0x95 at flash address a **[obs]** bytes / **[inf]** semantics |
| `87` | `87 s0 94 d0 95 aL aH n data[n]` (n ≤ 0x20 in practice, code allows < 0x4A) | 1 B, poll 10000 | program n bytes at a with area select s0/d0 (0x4b2540) **[obs]** |
| `8c` | `8c 00 94 00 95 aL aH 20 data[32]` | 1 B, poll 10000 | fast code program, only after the `98 04` preamble for HC89F105A*/3421B/3531B/HC89F0322/0332 and similar (0x449f30) **[obs]** |
| `86` | `86 s0 94 d0 95 aL aH n` | `03` + n bytes (reads 0x21), poll 10000 | read n (≤ 32) bytes (0x4b23d0) **[obs]** |
| `89` | `89 aL aH n` | 2 B `03 r`, poll 100 | "FlashReadModeSet" (0x4b2960) **[obs]** |
| `8a` | `8a n` | 64 B: `03 r d[32]`, poll 100 | "Read1stChannel": n bytes of data from IN[2] (0x4b2a10) **[obs]** |
| `84` | `84 d0 ff` | 1 B `03`, then a **second** IN report of 8 bytes | read 8 bytes at 0xFFD0 (CHIP ID / UID area) (0x44c390) **[obs]** |
| `8b` | `8b …` | 2 B | used in 0x44be60 (CRC/run) **[?]** layout |
| `5a` | `5a` | 1 B, poll 20 | after programming when "LoadAppAfterDownload" is on — run user program **[inf]** (0x449050) |
| `35` | `35` | none | reboot the HC-LINK after an offline-image download (0x4437d0) **[obs]** |

Parameter details **[obs]** unless tagged:

- `71` D..G by caller: connect, PowerSelect 1/2 → power-down routine 0x447c10: `D=0 E=0 F=0x0A
  G=0x31`, retried up to 100× with `G=0xB1`, message "Power downing, please wait..."; PowerSelect 3 →
  0x447d80 (`0, 0x1B, 0x32, 0x0A`, "Power on please..."); PowerSelect 4–8 → `D=0x80 E=0 F=0x37 G=0`;
  9–13 → `D=0xC0 …` (0x447a20). Verify (0x448620) sends `71 00 00 B 00 C 20 00 37 00` first and
  restores `71 (A+block[0x1fd]) 00 B 00 C 20 00 37 00` after **[obs]**; meaning of D..G **[?]**
  (F/G look like a VDD-detect level/time and a mode; `0x31` vs `0xB1` = retry flag **[inf]**).
- `90` `mode` byte = f(PowerSelect = block+0x1c4): low bits `01` for types 1,4,7,9,12; `02` for
  2,5,8,10,13; `00` for 3,6,11; OR `0xC0` for 4–8, `0x80` for 9–13 (table at 0x447a10) **[obs]**.
  `pdt` = block+0x1c5 (`PowerDownTime`, possibly overridden from settings at 0x44132d), forced 0 when
  the low bits are 3 **[obs]**. Reply `03` = connected, anything else = fail ("芯片连接失败") **[obs]**;
  the stock unit answered `05 01` after 2.55 s (session2:24).
- `98 04` instruction block chosen by `block[0x1fe] & 0x18`: `0x08` → `53 8e 75 | 00 01 74 | 91 fe 90 |
  00 00 f0`; `0x10` → `51 8e 75 | …` (same rest). Byte-reversed this is
  `MOV 8Eh,#53h/#51h; MOV A,#01h; NOP; MOV DPTR,#0FE91h; MOVX @DPTR,A; NOP; NOP` **[inf]** (8051
  opcodes 75/74/90/F0). Sent after `90` even if `90` failed (session3:214, reply `04 01`) **[obs]**.
- `88`/`87`/`86` area selectors come from the chip INI `[IND_SFRADDR0]`/`[IND_SFRDATA0]` (§9.4): code
  sector erase `0D/D2`, mass erase ("ForAllBlock") `0C/C3`, option `0E/A5`, EEPROM/data per INI;
  `00/00` = plain code read/program **[obs]** (0x4481b0, 0x448df0, 0x449f30).
- Erase granularity: code sectors of `EB_SECTOR_SIZEInCodeArea` (0x80) inside 1 KB blocks selected by
  the bitmap at block+0xb0..0xb7; erase address = sector × 0x80 **[obs]** 0x4481b0.
- Program/verify granularity: 1 KB blocks (bitmap +0xb0..), 32 packets × 32 bytes per block, address
  advances by 0x20 **[obs]** 0x449f30, 0x448620.

### 4.2 Sequences (LINK path) **[obs]**

Connect (`CFlashBurner` +0xc8 = 0x4474f0) — matches session2:14–24 byte for byte:
```
30 01                                  -> 03
71 07 00 f4 00 e8 03 00 00 0a 31       -> 03      (power-down/setup, type 1)
90 08 68 6a 73 00 00 00 00 00 00 00 00 01 02   -> 03 (ok) | other (fail)   [up to 500×2 s]
[98 04 51 8e 75 00 01 74 91 fe 90 00 00 f0 -> 03]  (only if block[0x1fe]&0x18 = 0x10 / 0x08 variant)
```
(`08 68 6a 73` = HC89S003AF4 `JTAGForCHIP_ID`; BF6 sends `38 …`, F1603 `58 …`, session3:138/210.)

Operation wrappers (+0x30 erase, +0x34 …) call connect, then the operation (+0x104 erase, +0x108 program,
+0x10c verify, +0x110 option, +0x114 blank check, +0x124 SN/ID, +0x128 read/CRC …), then the end
sequence. End of session (+0xcc with arg 0 = 0x447a20):
```
70 03          -> 03       (power off)
Sleep 100 ms
70 04          -> 03       (normal)        | 70 08/0a, 70 09 when "keep power"/LoadAppAfterDownload
"OffLine"      -> 03
```
Erase (+0x104 = 0x4481b0): `88 0d 94 d2 95 aL aH 01 88` per selected sector (or one `88 0c 94 c3 95
00 00 01 88` mass erase when block+0x3b bit4); if EEPROM/option bits: `81 94 00 01 0d`, `81 95 00 01
d2`, `87 s0 94 d0 95 … 01 88`, … then `81 94 00 01 0d`, `81 95 00 01 00`.
Program (+0x108 = 0x449f30): optional `98 04 …` preamble, then per 1 KB block 32 × `87 00 94 00 95 aL aH
20 <32 B>` (or `8c …`), then data/EEPROM (`87 s 94 d 95 …`, s/d = block+0x92/0xa2) and option
(s/d = +0x96/+0xa6) areas, then verify (+0x124).
Verify (+0x10c = 0x448620): `71 00 00 …`, then `86 00 94 00 95 aL aH 20` per 32 B, compare, `71` restore.
Read/CRC (+0x128 = 0x44a840): `89 aL aH 04`, `8a 20`, `98 02 …` "RunInstruct", `86 …`.

### 4.3 PM path (version string "PM") **[obs]** — not used by the HC-LINK

When the connected programmer is an HC-PM (0d28), the same burner uses a different set:
`21` "SetOnlineMode" (1 B, poll 4), `22 A B C_lo C_hi 01` ×3 "SetParameterForOnLine" (2 B), `24 id0..3
w b0..b5 t pdt` (3 B, poll 5), `25`/`26`/`27`/`28`/`2d`/`2f`/`20` (erase/blank/program/verify/SN/…,
2 B `03 r`), `14`/`15` (16-bit address write/read 32 B), and `12`/`13` (24-bit NOR write/read, see 4.4).

### 4.4 Offline image download (HC-LINK NOR flash) **[obs]** 0x4437d0

Used by "download to programmer" (burner +0xa0). Chunks of 32 bytes:
`12 a0 a1 a2 20 <32 B>` → 1 B `03` (poll 4); read back with `13 a0 a1 a2 20` → 32 B. Layout written:
0x018000 = 0x200-byte parameter block (§9.4), 0x01E000 = 0x100 option image, 0x020000 (0x030000 when
block+0x21dbe set) = code in 4 KB steps (`Sleep(5)` between chunks), 0x01A000 = 0x80 data; every region
is read back and compared, then `35` reboots the HC-LINK. The INI `[AddressAssign]` gives the same
addresses (CodeAddress 0x20000, DataAddress 0x1A000, BootAddress 0x1C000, OptionAddress 0x1E000).

## 5. Parameter block (FLASH, 0x200 bytes) **[obs]** INI parser 0x43a800

Built from the decrypted chip INI; sent to the probe only as part of the offline image (NOR 0x18000)
and piecewise in `30/71/90/88/87/86` packets. Partial map (heuristic extraction, offsets per store):

| Off | Size | INI key | Off | Size | INI key |
|---|---|---|---|---|---|
| 0x01 | 1 | COMMU_TYPE INIT_VALUE | 0x24 | 4 | JTAGForCHIP_ID0..3 |
| 0x21 | 1 | BitSize | 0x38 | 1 | OS |
| 0x39–0x3b | 3 | PM51_MODE0 CODE_E…OPTION_V flag bits, ReadAck | 0x3c–0x3f | 4 | EraseSelect times |
| 0x40 | 4 | ROM SIZE / ISP | 0x44/0x46 | 2+2 | ISP SERIS / NAME |
| 0x54 | 1 | IAP | 0x80–0x86 | 4×2 | CODE/DATA/BOOT/OPTION StartAddr |
| 0x88–0x97 | 16 | IND_SFRADDR0[0..15] (+0x88 ForAllBlock on mass erase) | 0x98–0xa7 | 16 | IND_SFRDATA0[0..15] |
| 0xb0–0xb7 | 8 | 1 KB block bitmap (from file/UI) | 0xc0–0xc5 | 6 | EB/PV_DBO_FLAG |
| 0xc6–0xcc | 4×2 | EB_SECTOR_SIZE | 0xce–0xd1 | 4 | EB_SECTOR_NUM |
| 0xd2–0xd8 | 4×2 | PV_SECTOR_SIZE | 0xda–0xdd | 4 | PV_SECTOR_NUM |
| 0x18e–0x191 | 4 | FLASH_BLANKValue | 0x194/0x196 | 2+2 | SN_ID |
| 0x198/0x19a | 2+2 | SN/ID_ADDRESS | 0x19c/0x19d | 1+1 | SN/ID_SIZE |
| 0x1ae/0x1b0 | 2+2 | IND_SFRADDR1/DATA1 | 0x1b9 | 1 | FUN_EEPROM_EN_FLAG |
| 0x1be | 1 | JTAGTckTime | 0x1bf | 1 | PORTime |
| 0x1c0 | 2 | DACKMaxCount | 0x1c4 | 1 | PowerSelect (UI/settings) |
| 0x1c5 | 1 | PowerDownTime | 0x1f6–0x1fc | | Calibration |
| 0x1fd | 1 | (PM51OperataInfoInEEProm, TCK offset) | 0x1fe | 1 | PM51_MODE0 Cpu/11CEN/spassword bits |

## 6. ARM family (HC32, Choice 2) **[obs]** CommunicationUtility.dll + 0x4ad8d0…0x4ae860

Frame: `F2 cmd FF p…`, reply byte 0 = `24` ('$'). 4-byte addresses are **big-endian**.

| Cmd | OUT | IN timeout | Export / meaning |
|---|---|---|---|
| `00` | `F2 00 FF` | 1000, up to 3× until not '$' | `Hand` |
| `EC` | `F2 EC FF v` | 1000 | `ConfigureVdd(v)` |
| `EB` | `F2 EB FF a b c d` | 1000 | `ConfigureAlgorithm`; HC-Programmer passes cfg[0x18], mode (2 = external SPI flash read), cfg[0x60], cfg[0x63] (0x431590…) |
| `F8` | `F2 F8 FF` | **3000** | `InitMCU` (connect/halt) |
| `EA` | `F2 EA FF` | 1000 | `UnInitMCU` |
| `E9` | `F2 E9 FF` | 1000, raw reply returned | `CheckVersion` |
| `FC`/`FD` | `F2 FC|FD FF A3 A2 A1 A0` | 5000 | `EraseMcu(addr, flag)`: `FC` when flag = 0, `FD` when flag ≠ 0 (`(flag != 0) - 4`, 0x100020c0) **[obs]**; which one is page vs mass erase **[?]** |
| `FE` | `F2 FE FF` | 10000 | `EraseFlash` (HC-LINK external/offline flash) |
| `F6` | header `F2 F6 FF A3 A2 A1 A0 01` then raw 64-byte data reports | caller (5000) each, '$' each | `WriteFlash` (offline flash) — sub `01`; 1 KB per call from 0x430380 |
| `F6` | same with sub `02` | caller (10000) | `WriteCode` (target) |
| `FF` | `F2 FF FF A3 A2 A1 A0 n data[n]` | 1000 | `WriteOption` (n = 0x10) |
| `F4` | `F2 F4 FF A3 A2 A1 A0` (write length n+1) | caller | `ReadFlash`: reply = n raw bytes |
| `F7` | `F2 F7 FF A3 A2 A1 A0` | caller | `ReadCode`/`ReadOption`: reply n bytes; `00 42 00` = error |
| `E3` | `F2 E3 FF hi lo` | 1000 | pack +0x48: read 64 B |
| `E4` | `F2 E4 FF hi lo d[32]` | 1000 | pack +0x2c: write 32 B (offline flash, 0x430380) |
| `E7` | `F2 E7 FF n` | 4000, reply `03` | pack +0x8c, n = cfg[0x26] (after a successful connect, 0x431d40) |
| `E8` | `F2 E8 FF …` (OtherCmd) | 1000 | 0x430330 **[?]** |
| — | `00 70 n` | (status read +0x98: `03`) | pack +0x90 target power |
| — | `00 31 b0 b1 b2 b3` / `00 32` | 500 | UART bridge on (baud LE32) / off |

Typical ARM op (0x432830, 0x431970): `ConfigureAlgorithm` → `InitMCU` → `ReadCode`/`WriteCode`/
`EraseMcu`/`WriteOption` → `UnInitMCU` **[obs]**. ARM `.ini` (§9.2) supplies IDCode, ROM size and the
option-byte defaults **[obs]**; how they map into cfg[0x18]/[0x60]/[0x63] **[?]**.

## 7. OTP / MTP families (Choice 1/3/5/6) **[obs]** COtpUsbPack 0x68c8ec, COtpMtpUsbPack 0x68c830

Success byte `01`; status read = pack +0x90 (0x4b3440): up to 4 × 2000 ms reads.
Addresses 24-bit little-endian (`a0 a1 a2`) or 16-bit (`a0 a1`).

| OUT | Reply | Meaning |
|---|---|---|
| `01 p[32]` | `01` | load 32-byte chip parameter block (+0xb4, 0x4b3620). Source: burner+0x111a0; the first 32 bytes of the chip's `.cif` match the firmware's parameter layout (byte 9 = word width 0x0E/0x10) **[inf]** |
| `20 x0 x1 x2 x3 x4` | `01` | start operation (+0xa0, 0x4b3980; MTP variant 0x4b2ae0 adds 2 bytes) |
| `04 02` | `01 v` | status/progress (+0x94, 0x4b3790); polled up to 50× until v = 1 |
| `21` | `01` | (+0xa4, 0x4b3a30) |
| `12 a0 a1 a2 n d[n]` | `01 …` | NOR write 32 B (+0x28) |
| `13 a0 a1 a2 n` | n B | NOR read (+0x38) |
| `14 a0 a1 n d[n]` | `01` | target write (+0x30) |
| `15 a0 a1 n` | n B | target read (+0x40) |
| `16 a0 a1 a2 n` | n B (2000 ms) | read (+0x3c, e.g. `16 00 20 00 20` = config area 0x2000) |
| `26 a0 a1 a2 n` | `01` then n B | read with status (OTP +0x44); MTP variant returns data directly |
| `06 a0 a1 a2 a3 02` | `01`, then 5-byte report | read 32-bit word (+0xa8, 0x4b3ac0) |
| single byte `cc` | — | +0x9c/0x3740 style raw commands **[?]** |

Sequence seen in COtp read (0x464020): `01 <block>` → `20 …` → poll `04 02` → `16 …`/`26 …` → `04 02`.
The firmware-side driver 3 table (existing notes §4.3) uses the same command numbers (0x01 block, 0x12–0x16,
0x20, 0x26) **[inf]** consistent.

## 8. RISC-V (HC32W, Choice 4) **[obs]** CRsicvUsbPack 0x695cc4

Command in byte 0, 32-bit address **big-endian**, reply `03`, read timeout 4000 ms:
`FE` connect/init (+0x24), `F6 A3 A2 A1 A0 n d[32]` write (+0x28), `E4 A3 A2 A1 A0 n d[32]` (+0x2c),
`F4 A3 A2 A1 A0 n` read (+0x38, data returned in the reply), `70 n` power (+0x90), `31 b0..b3` /
`32` UART bridge. HC-Programmer can also talk to RISC-V targets over a serial port ("SingleLine
9600…115200", `CnComm`, global 0x6f2da8) with the same frames **[obs]**. `DEV/RSICV/Burnfiles/*.bin`
are RAM loaders for 0x20000000 (checksum, 2.4 GHz test) and 52-byte bootloader stubs for 0x1F803F80
**[obs]** names / **[inf]** role.

## 9. Firmware update (bootloader) **[obs]** pack slots +0x4c…+0x64, session1

`Update` (ASCII) → device reboots into "HOLYCHIP BOOTLOADER UPDATE" (same VID:PID), then:
`05` version (`LINK_IAP V2.00`), `00` unlock (reply `00 …`), 236 × `02 08 00 50 00`… erase 1 KB pages
0x08005000–0x0803FC00 (big-endian address; ~24 ms each), then for each 32 B: `03 A3 A2 A1 A0 d[32]`
(reply[0] = `00`) followed by `04 A3 A2 A1 A0` read-back (32 B) and compare, `01` lock, `06` reset (no
reply). session1:85–31337 (HC-Programmer under Wine stopped at 0x08022960), 62671–132363 native finish.

## 10. Capture decode

| Capture | Lines | Content |
|---|---|---|
| session1 | 3–15 | stale IN completions (`09`, `ff`), cancelled reads |
| session1 | 17–25 | `GetVersion` → `LINK V1.0.0.12`; `GetIapVersion` → `LINK_IAP V2.00`; `Update` → `03 70 64 61 74 65` |
| session1 | 29–82 | re-enumeration as bootloader (control transfers) |
| session1 | 85–132363 | bootloader update (§9): 2 HC-Programmer attempts (fail at 0x08022960/0x08022a60), then native tool runs |
| session1 | 132409–end | 9 HC89 read attempts, each: `GetVersion`, `Choice\0`, `OnLine`, `30 01`, `71 07 00 f4 00 e8 03 00 00 0a 31`, `90 08 68 6a 73 …01 02` → `05 01` after ≈2.55 s, `70 03`, (100 ms) `70 04`, `OffLine` (one at 132509 has no tail) |
| session2 | 2–72 | 2 complete HC89S003AF4 attempts as above |
| session2 | 74–94 | third attempt, capture ends while waiting for the `90` reply |
| session3 | 4–74 | 2 × HC89S003AF4 (`90 08 …`) |
| session3 | 77 | lone `71 07 …` (another program instance / aborted) |
| session3 | 82–116 | HC89S003CF4 attempt (same ID `08 68 6a 73`) |
| session3 | 118–188 | 2 × HC89S003BF6: `71 00 00 f4 …` (A = 0) and `90 38 68 6a 73 …` |
| session3 | 190–228 | HC89F1603: `90 58 68 6a 73 …` → `05 01`, then `98 04 51 8e 75 00 01 74 91 fe 90 00 00 f0` → `04 01`, `70 03`, `70 04`, `OffLine` |

Distinct OUT commands in all three captures: `GetVersion`, `GetIapVersion`, `Update`, `Choice`, `OnLine`,
`OffLine`, `30`, `71`, `90`, `98 04`, `70 03`, `70 04`, bootloader `00 01 02 03 04 05 06` **[obs]**.
Distinct IN status values: `03` (ok), `05 01` (`90` failed), `04 01` (`98` failed), `00` (bootloader ok)
**[obs]**. BF6's INI says `JTAGTckTime = 0x35` but the packet carried `A = 00` → block+0x1be is
overridden somewhere (0x441102, settings "SWDTckTime"?) **[?]**.

## 11. File formats

### 11.1 Mcu.ini / setting.ini **[obs]**
`[SERIES] SERIESi = <family> Series` (FLASH, OTP, ARM, MTP, RISC-V in that order = Choice 0–4); each
family section lists sub-series; each sub-series has `TYPE = n` and `MCUi = <part>`. The part name selects
`DEV/<family dir>/<part>.<ext>`: FLASH → `FLASH/<part>.dll` (encrypted INI), ARM → `ARM/<part>.ini`,
OTP/MTP → `CH_DEV/<part>.dev` + `CIF/<part>.cif`, RISC-V → `RSICV/<part>.ini`.
setting.ini `[SET]`: `LinkVer`/`FmVer` = accepted firmware strings (comma list), `CheckFmVer`,
project-file suffixes (`hpf` ARM, `hcf` FLASH, `hc` OTP/MTP, `hvf` RISC-V), `InitMcyu` default part.

### 11.2 ARM `.ini` **[obs]**
`[MCU] Serial` (0 = F0, 1 = F1), `DeviceType` (0 low/1 mid/2 high density), `IDCode` (e.g. 0x03040410);
`[ROM] SIZE`, `WriteProBlock`; `[OPTION_EN]` which option fields are editable; `[OPTION_INIT]`
defaults (`ReadProtection = 0xA5`, `Data 0/1(H)`, `WritePro0..3`); `[ROOL] Address/Length`
(0x1FFFF880, 8 — UID/extra area). STM32F1-style option bytes **[inf]**. `HC88L051F4.ini` is empty.

### 11.3 RISC-V `.ini` **[obs]**
`[MCU] CP_ID`, `CP_ID_ADDR` (0x1F803F24); `[FLASH] SIZE ARR Valid` (0x10000000), `[OTP]`
(0x1F800000, 16 KB), `[RAM]` (0x20000000), `[BOOTLOADER] ARR` (0x1F803F80), `[24GTEST] ENABLE file`,
`[SPECIAL] Retain_the_power_off`.

### 11.4 FLASH `DEV/FLASH/<part>.dll` — encrypted INI **[obs]**
Encryption.dll `PDecryptFile` (0x10003660) → `AesTool::Decrypt` (0x100023a0) → CBC loop 0x100020d0:
**AES-128-CBC, IV = 0, key: see re/keys.txt (local)** (.data 0x101689c0,
expanded by 0x10001000/0x100011a0 at DLL init 0x1011c4b0; 10 rounds; padding flag 0x10168bb8 = 0, so
no PKCS#7). Plaintext = 16-byte header holding the payload length as ASCII decimal (`"%d"`), then the
payload. Encryption (0x10002270) is the reverse. All 113 files decrypt to GB18030 INI text
(`tools/re/hcdecrypt.py`, output in `re/flash_ini/`). Sections: `[MCU] SERIES`, `[COMMU_TYPE]`
(JTAG 0/SWD 1), `[ROM] SIZE`, `[CHIP_ID] ADDR`, `[FLASH_SC]` (ICP password address/size),
`[OPTION_INIT_VALUE]`, `[OPTIONn]` (UI option bits: ADDR, BIT_START/END, ITEMk_VALUE),
`[MODE_ENABLE]`, `[ISP]`, `[JTAGForCHIP_ID]`, `[PM51_MODE0]`, `[IND_SFRADDR0]` (area-select pairs for
`88/87/86`), `[DataBootOption_FLAG]`, `[EB_/PV_SECTOR_SIZE/NUM]`, `[FLASH_BLANKValue]`, `[SN_ID]`,
`[IND_SFRADDR1_DATA1]`, `[PM51OperataInfoInEEProm]` (PORTime, DACKMaxCount, PowerDownTime, JTAGTckTime),
`[EraseSelect]`, `[AddressAssign]`, `[Calibration]`, `[Speical]`, `[IAPICPInit]`, `[Interface]`.
Same key presumably protects other files written with `PEncryptFile` (project files `.hcf` …) **[inf]**.

### 11.5 OTP/MTP `.dev` and `.cif`
`.dev` = plain GB18030 INI **[obs]**: `[General]` (Device, ChipID, ChipID_Addr, ChipType, FileVersion,
CheckFmVer, BuildParam, SingleLine, SignatureCode, PassAddr), `[ROM]/[RAM]/[STACK]` (Start, Size,
BitWidth, DummyBit), `[RegisterGroups]`, `[OTPOption]` + `[OTPOptionN_ItemM]` (option words at 0x2000…),
`[EVOption]`, `[PRO_CMD]` (`CMDn_Name/Val`), `[Package]`, `[SpecialChips]`, `[InitVdd]`, `[McuFlag]`,
`[CRC]`, `[SN]`, `[SC]`, `[EEPROM]`, `[BANK0/1]`, `[CheckConfiguration]`, calibration ranges.
`.cif` = 2048-byte binary **[obs]**; bytes 0–31 look like the driver-3 parameter block (byte 9 = ROM word
width 0x0E/0x10, matching `.dev [ROM] BitWidth`) **[inf]**; bytes 0x30+ hold 16-bit little-endian
tables (e.g. `04 f2 19 0c …`) **[?]**.

## 12. Open questions

1. FLASH `71` fields D–G and the `70 n` values (04/08/09/0a) — names come from PowerSelect (block+0x1c4);
   need the settings-dialog code (0x441231) or a live test with a meter.
2. Why the BF6 `71` carried `A = 00` although its INI says `JTAGTckTime = 0x35` (override at 0x441102).
3. Exact semantics of SFR 0x94/0x95 pairs (HC89 indirect flash controller) and of `89/8a/8b/84`.
4. ARM `ConfigureAlgorithm` byte meanings (cfg offsets 0x18/0x60/0x63) and `F2 E7/E8`; how ARM `.ini`
   values reach the probe.
5. OTP/MTP: full meaning of `20 x0..x4`, `04 02` states, `.cif` content beyond byte 31, and the
   `[PRO_CMD]` table usage.
6. `GatFlash` ASCII command (ARM pack +0xa0) — reply format.
7. PM-path commands `21/22/24–2f` belong to the HC-PM programmer (0d28:0204); whether HC-LINK firmware
   also implements them is not checked here.
8. Not decompiled: `CArmIspHidPack`/`CArmIspUsbPack` (ISP over UART/USB, 0x4ae910–0x4b1600) and
   UI-driven paths (SN/ID auto-increment, calibration `[Calibration]`).
