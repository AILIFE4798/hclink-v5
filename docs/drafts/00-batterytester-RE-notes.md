> Superseded by docs/01-hardware.md … docs/50-common.md; kept as evidence trail.

# HC-LINK V5 reverse-engineering notes (static, 2026-11-08)

Software: HC-Programmer V1.0.5.9 (holychip.cn page "全系列仿真烧录工具", /Development/index/id/62.html)
- archive `~/.cache/opencode-scratch/holychip-sw/dl/HC-Programmer_V1.0.5.9.7z` (16,923,438 B,
  SHA-256 dbfb450c…ec30), extracted `…/holychip-sw/x/HC-Programmer V1.0.5.9/` (NOT executed)
- holychip.cn serves an incomplete TLS chain: use `--cacert ~/.cache/opencode-scratch/holychip-sw/ca-bundle-holychip.pem`
  (system bundle + DigiCert "Encryption Everywhere DV TLS CA - G2" intermediate). Never -k.
- HC-Programmer.exe (PE32), CommunicationUtility.dll, Encryption.dll, hidapi.dll
- DEV/FLASH/<chip>.dll = per-chip definitions, ENCRYPTED (entropy 7.96), incl. HC89S003AF4.dll (5264 B)
- Firmware/LINK.bin = HC-LINK V5 app image, plain Cortex-M3, base 0x08005000 ("LINK V1.0.0.14"),
  Firmware/HEX/LINK_V5_IAP_APP.hex = bootloader ("LINK_IAP V1.01", 0x08000000) + older app.

USB: HC-LINK V5 = 0d29:0204 "ARM DAPLink CMSIS-DAP", HID only (interface 3), 64-byte reports, no
report IDs. Firmware is ARM DAPLink (source paths source/daplink/...) on an STM32F103.
hidraw node is root-only: `sudo chmod 666 /dev/hidrawN` (resets on replug) or add a udev rule.

Firmware analysis (Ghidra via REA, ELF wrapper `~/.cache/opencode-scratch/holychip-sw/re/link_app.elf`):
- FUN_08007a70 = DAP_ProcessCommand (standard IDs 0x00-0x16), vendor 0x80-0x9F -> FUN_08007b4c
  (stock DAPLink vendor cmds 0x80-0x8C: version, UART, MSD...).
- FUN_08006050 = Holychip HID handler, keyed on the first report byte:
  0x00 counter++, 0x31/0x32 UART bridge on/off (USART3 0x40004800), 0x70 power?, 0xE4/0xEF reply 0x24,
  0xE5 read STM32 UID (0x1FFFF7E8, 12 B), 0xE6 key setup (bytes 1-7 -0x55, 8-15 +0x56) -> also UID reply,
  0xE7 <n> interface/pin setup (FUN_0800670c), 0xE8 reset into bootloader, 0xEA ?, 0xEB a,b,c,d
  selects a driver table (RAM 0x2000016c/0x184/0x190/0x178/0x19c) = protocol/entry mode,
  0xEC <n> target power (0 / 1 / 2 -> FUN_080253fc / 08025480 / 080256d8), 0xED/0xF4/0xF6/0xF7/0xFC/
  0xFD/0xFE/0xFF = HC-LINK internal flash (offline image store) read/write/erase, 0xF9 ?
  "2STOP" guard string at RAM 0x200053cd.
- Hypothesis: the target protocol (HC89 two-wire = "SWD" in Holychip docs) is reached through the
  standard DAP_* transfer commands, re-routed via the 0xEB driver tables. The chip-level sequence
  (addresses, erase/program steps) lives in the encrypted DEV/FLASH/HC89S003AF4.dll + HC-Programmer.exe.
Do NOT send unknown commands blindly: 0xE8 reboots the HC-LINK into its bootloader, 0xEC switches
target power, 0xFE/0xFF write the HC-LINK's own flash.
Earlier (before this analysis) a DAP_Info sweep (cmd 0x00 ids 1..0xFF) left the HID endpoint
timing out — note cmd 0x00 is ALSO the Holychip "counter++" command in FUN_08006050.

## Live session 2026-11-08 (Wine + usbmon, captures/session1.jsonl)
- HC-Programmer under Wine needs: winebus "Enable SDL"=0 (else no hidraw bus), and LANG=LC_ALL=zh_CN.UTF-8
  (locale generated with locale-gen). Reason for the locale: settings page dialog 184 in the EN (1033)
  resource lacks control 1247, DDX_Control -> SubclassWindow(NULL) -> CNotSupportedException
  ("不支持尝试执行的操作") when opening 设置. The zh-CN template (2052) is complete.
- First host command is ASCII: OUT "GetVersion" -> IN "LINK V1.0.0.x". The software requires LINK V1.0.0.14
  ("固件版本不匹配，请更新固件"); the user's HC-LINK shipped with V1.0.0.12.
- Firmware update: app sends "Update" -> device reboots into bootloader "HOLYCHIP BOOTLOADER UPDATE"
  (same VID/PID 0d29:0204, LINK_IAP V2.00). Bootloader commands (see tools/hclink_boot.py):
  00 unlock, 01 lock, 02 addr erase 1 KB, 03 addr+32B program, 04 addr read 32B, 05 version, 06 reset.
  Under Wine each OUT/IN round trip takes ~1.7 ms and HC-Programmer gives up after ~20 s ("校验失败")
  at ~0x08022A00 (both attempts, all written blocks verified OK). Finished natively with
  `tools/hclink_boot.py finish LINK.bin` + `reset` -> HC-LINK now reports "LINK V1.0.0.14" (2026-11-08).

## HC-LINK V5 host protocol (online read, captures/session1.jsonl, read2.t0)
GetVersion -> "LINK V1.0.0.14"; "Choice" -> 03..; "OnLine" -> 03; `30 01` -> 03;
`71 07 00 f4 00 e8 03 00 00 0a 31` (settings: power / timings) -> 03;
`90 08 68 6a 73 00 00 00 00 00 00 00 00 01 02` (connect + read) -> after 2.5 s `05 01` = FAIL
("芯片连接失败！请检查密码是否正确、外部复位是否有效、芯片型号是否匹配。"); then `70 03`, `70 04`, "OffLine".
=> the HC89 two-wire protocol runs inside the HC-LINK firmware; the host sends only a few commands.

## Wire-level capture of that failed read (ESP32 icpprobe `SCOPE`, captures/scope1.txt)
VDD (GPIO14) rises; pin 8 (LCD CS) starts toggling 136 us later = stock firmware booted (no debug
entry); pin 4 (SCK) clocks ~300 kHz from 1.08 ms for 2.5 s; pin 18 (SDA) stays LOW the whole time.
Holychip's own wiring sheet (HC-Programmer PIN/HC89S003AF4.pdf, SWD adapter): chip pin 4 -> TCK/SCK,
pin 18 -> TDO/SDA, pin 7 GND, pin 9 VDD. => HC-LINK SDA (TDO/SDA) is not reaching pin 18 (check wiring).

## Power follower test (2026-11-08, captures/fscope1.txt)
HC-LINK VCC rewired by the user to ESP32 GPIO10 (sense only); icpprobe `FSCOPE` drives tester VDD
(GPIO14) when GPIO10 is high. VDD follows ~0.7 ms after the HC-LINK switches on; the stock firmware
boots ~0.12 ms after VDD (pin 8 LCD CS toggles); SCK clocks from ~0.4 ms after VDD; SDA (pin 18)
never changes. HC-Programmer again: "芯片连接失败". => not a supply problem.
Working hypothesis: the stock firmware turns P0.3/SCK and P2.1/SDA into GPIO outputs (BAT1_EN /
BAT2_EN) ~0.1 ms after power-on, before the HC-LINK starts (~1 ms), so two-wire attach is impossible
with the HC-LINK's timing. Other possibility: ICP password (FLASH_SC, 32 bit) set by the maker.
Full datasheet: docs/dl/holychip/HC89S003A_001A_Datasheet_Ver1.02_en.pdf (SHA-256 952e7860…940f),
§3.1.2 protection/password, §3.1.6.2 SWD mode, OPTION map (ERST_ENB @0x31, WAIT_TS @0x38).

## CORRECTION 2026-11-08 (captures/scope_unpowered.txt, fscope2.txt) — wiring, not firmware
With the tester UNPOWERED (passive SCOPE, no follower) pin 8 (hole 5, ESP GPIO12) still toggles
~31k times starting within 5 us of SCK, and its edges sit 0.3-0.9 us after SCK falling edges =
the HC-LINK's SDA is wired to hole 5 (pin 8, P0.0), NOT hole 4 (pin 18, P2.1/SDA). The earlier
"stock firmware boots and drives pin 8 at 0.12 ms" reading was wrong: that was HC-LINK SDA. The
"firmware grabs SCK/SDA" hypothesis is therefore unproven; the stock chip (removed by the user,
replaced with a blank HC89S003AF4) was never shown to be locked.

## Wire protocol from the HC-LINK side (2026-11-08)
Captured HC-LINK attempts (SDA landed on pin 8; captures/scope_unpowered.txt): SCK ~300 kHz, data
changes 0.3-0.9 us after SCK falling edges. Repeating 84-clock cycle: `0*5 1*2 0*6 1 0` + ~69 clocks
with the line released (no chip -> reads 1). First frame starts `0*7 1*15 ...`.
LINK.bin (V1.0.0.14) GPIO map: JTAG = TDI PB0, TMS PB1, TCK PC5, TDO PC8 (FUN_0800cfec/d1d4/d5d0/d840
IR/DR shifts). Two-wire/"SWD" uses SCK = PC5 (GPIOC bit 0x20) and SDA = PC8 (0x100), PC9 (0x200) =
level-shifter direction; SDA input = CRH nibble 8 (input pull), output = 3.
- FUN_08009b78: entry? 30 clocks SDA low, 30 clocks SDA high, then loop { FUN_08019720(1) (write),
  delay 10, SDA input, 16 clocks reading LSB-first (clock high, delay, low, sample), 2 extra clocks }.
- FUN_08013600 / FUN_08015cd0 / FUN_080182e8 / FUN_080198fc: 16-bit (or DAT_200083a1-bit) reads,
  same clocking; FUN_08008810: async (clockless) receive with timeouts on SDA (ISP/OTP?).
Next: decompile FUN_08019720 (write) and the 0x90 command handler to get the HC89 entry + ID read,
then implement it on the ESP32 (GPIO13 = SCK pin 4, GPIO11 = SDA pin 18, GPIO14 = VDD).

## Nuvoton blind mass erase attempt (2026-11-08, captures/perase1.txt) — user-approved, destructive
icpprobe `PERASE YES`: 30 power-on entry variants (std/alt reset seq, RST 0/1, waits 0-20 ms) each
followed by mass erase + check: every entry DID 0x0000, check never found the chip.
Afterwards (VDD from ESP32 ~2.89 V): pin 8 constant LOW even with pull-up (no 10 Hz LCD-CS activity
as on 11-07), pin 18 floats, pin 4 LOW. Either the HC-LINK (cable still attached to pins 4/8) idles
its SCK/SDA LOW (its idle routine resets PC5/PC8), clamping DAT and RST, or the chip got erased and
is now held in reset via pin 4. Next: unplug the HC-LINK cable at the box, re-check LEVELS + INFO.

## VOLTS 2026-11-08 (tester powered from ESP32 GPIO14 = 2.93 V, HC-LINK cable still on pins 4/8)
pin 18: 0 mV; pin 8: 481 mV steady; pin 4: 534 mV steady. ~0.5 V only on the two HC-LINK lines =
clamped through the HC-LINK's (unpowered target-side) I/O protection diodes. => every Nuvoton
attempt made while the HC-LINK was attached (PERASE today) is INVALID (DAT/RST clamped -> DID 0x0000).
The 11-07 tests (no HC-LINK) remain valid. Open hypothesis: STM8S003F3-pinout chip (N76E003 is
pin-compatible with it): pin 4 NRST, pin 18 SWIM, pin 8 VCAP (~1.8 V). On 11-07 pin 8 read ~50 %
high with BOTH pull-up and pull-down (stiff mid-level node) — consistent with VCAP. Verify with
VOLTS after the HC-LINK cable is unplugged at the HC-LINK box.

## 2026-11-08: chip hypothesis WCH CH32V003F4P6 (fits every measurement so far)
HC-LINK unplugged, tester powered from ESP32 GPIO14 (2.9 V): pin 8 = clean 0/3.04 V square ~10 Hz
(digital GPIO -> not STM8 VCAP), pin 4 = 0 V driven (GPIO output -> not N76E003 P2.0), pin 18 = 0 V
driven at 400 ms but released/high for >130 ms after power-on (HCREPLAY readback). HCREPLAY with a
4 s hold: chip boots normally (FUNSEK splash "25.07.1", then main screen) -> the Holychip sequence
does not halt it (the earlier "white screen + 4 LEDs" was my 0.13 s power window). The "answer"
bits in HCREPLAY were the RC of the MOSFET gate on pin 18 (scaled with time, not clock count).
CH32V003F4P6 TSSOP20 (WCH datasheet): 4 = PD7 (GPIO after reset, NRST only via option bytes),
7 = VSS, 8 = PD0, 9 = VDD, 18 = PD1/SWIO (1-wire debug, enabled after every power-on/reset),
6 = PA2/A0, 20 = PD3/A4. Header GND, VDD, NC, 18 (SWIO), 8 (PD0), 4 (NRST) = WCH-LinkE layout.
Next: read the chip ID over SWIO (WCH-LinkE + minichlink/wlink on Linux, or ESP32 bit-banged SWIO
ported from ch32fun) shortly after power-on, before the firmware repurposes PD1.

## SWIO (CH32V003) attempts from the ESP32 (2026-11-08, captures/swioid1.txt, swioid2.txt)
firmware/icpprobe/swio.h = port of Charles Lohr's ch32v003_swio.h (esp32s2-cookbook, MIT/BSD;
reference copy ~/.cache/opencode-scratch/ch32-swio-ref/, SHA-256 d067fb25…6122). Command
`SWIOID <delay_ms> <t1coeff> <hold_ms>`: power-on via GPIO14, write 0x7E/0x7D = 0x5aa50400, read
0x7D/0x7C/0x7F/0x11. Result: no link at any delay (0-50 ms) or t1coeff (6-40): reads are 1s with a
few leading 0s (line recovering, nobody driving) or all 0s at t1 >= 24; no 0x5aa5xxxx echo.
Open: chip not CH32V003, or the bit-banged ~0.1 us pulses do not survive pin 18's MOSFET-gate
network (1k + 100k + 8205A gate) / wiring. Needs a waveform look (logic analyzer) or a genuine
WCH-LinkE as reference. The user's WCH-Link is a CH549-based original WCH-Link (1a86:8010, fw 2.01),
`wlink status` -> "Invalid payload length"; believed not to support CH32V003 1-wire SDI.

## Power-up fingerprint (2026-11-08, HC-LINK unplugged, VDD from ESP32 GPIO14, lines input/no pull)
captures/boot_fingerprint.txt (digital) + captures/padc1.txt (ADC, two identical runs):
 t after VDD   pin18   pin8    pin4
 0.3 ms        0 mV    229     362
 0.6 ms        0       396     1301
 1.0 ms        0       2003    2003
 >=1.5 ms      0       ~2780   0        (pin 8 stays high until ~305 ms, then 10 Hz 50 % square)
- pin 18: NO pull-up at any time (board has ~100k to GND via the MOSFET gate network).
  -> against N76E003/MS51 (P0.2 OCDCK quasi pull-up for 600 LIRC clocks after reset), STM8
  (PD1/SWIM pull-up during reset), CH32V003 (PD1/SWIO debug pin) and similar.
- pin 4: follows VDD only during the first ~1 ms (pull-up during reset), then 0 = released / GPIO.
- pin 8: follows VDD from the first sample, stays high (driven or pulled up), later the app toggles it.
Excluded by pinout: STM8S003F3, APM32F003 (pin 8 = VCAP), STC8G/STC8H/STC15 (VCC 8, GND 10).
Nuvoton ICP: no answer under valid conditions (PSCAN std+alt seq, PERASE std+alt) — stock firmware
still boots afterwards (camera). CH32V003 SWIO bit-bang: no answer. Holychip two-wire: only an
open-drain replay (invalid). The user states it is none of N76/HC89/CH32/STM8.

## HC-LINK with SDA on pin 18 (2026-11-08, captures/fscope3.txt, session3.jsonl)
User re-plugged the HC-LINK through the ESP32 rows: SDA -> GPIO11 row (hole 4 / pin 18), SCK -> GPIO13 row
(hole 6 / pin 4), VCC -> GPIO10 (follower), GND. HC-Programmer read (3.3 V, two-wire) as HC89S003AF4,
HC89S003CF4, HC89S003BF6 and HC89F1603 (all with SCK = pin 4, SDA = pin 18, GND 7, VDD 9 per the
PIN/*.pdf sheets): all "芯片连接失败". Pin 18 now carries the HC-LINK data (31k edges) but every
released bit reads 1 = the chip never drives SDA. The app does not start during the attempt (white
screen, 4 LEDs; pin 8 no 10 Hz) — but that is explained by the 300 kHz clocking on pin 4 alone, so
it is NOT evidence of a debug entry.

## SOLVED 2026-11-08: the MCU is an ARM Cortex-M0+, SWD on pins 18/8 (exact part still open)
ESP32 icpprobe `SWDSCAN`/`SWDID`/`SWDDUMP` (firmware/icpprobe/swd.h, bit-banged ARM SWD; HC-LINK
UNPLUGGED, VDD from GPIO14, pin 4 don't-care). SWCLK = pin 18 (GPIO11), SWDIO = pin 8 (GPIO12).
Answers at every delay/half-period and third-pin state (captures/swdscan1.txt, swdid1.txt):
- DPIDR 0x0BC11477  (generic ARM Cortex-M0+ SW-DP; does NOT identify the vendor)
- CPUID 0xE000ED00 = 0x410CC601  (ARM Cortex-M0+ r0p1)
- AP0 IDR 0x04770031, BASE 0xE00FF003 (ROM table), CSW 0x03000042
- Halted the core via DHCSR (0xE000EDF0 <- 0xA05F0003); DHCSR reads 0x03030003 = S_HALT set.
- SRAM 0x20000000 and boot ROM 0x1FFF0000 read OK; flash 0x08000000 and 0x00000000 FAULT (ACK 4)
  = read protection on (expected on a shipped unit). Option region 0x1FFF0E80/0x1FFFF800 also fault.
- Boot ROM 0x1FFF0000..0x1FFF07FF partly readable (captures/swd_sysmem.txt): readable 0x1FFF0000-03FF and 0x1FFF0600-07FF, rest faults.
  0x1FFF0000.. = value/complement halfword pairs (option-byte style); ASCII "6794"/"1794" at 0x1FFF0340/037C;
  0x5A5A5A5A/0xA5A5A5A5 at 0x1FFF0680; 0x1FFF06A8 = 0x1B0C07E9 (2025-12-27? factory date).
- ST-style flash controller: 0x40022000 ACR = 1, 0x40022020 (OPTR-like) = 0x00004001
  (STM32G0/PY32 layout would mean RDP = 0x01 = level 1, bit14 NRST_MODE = 1 -> pin 4 is GPIO).
  DBGMCU IDCODE 0x40015800 reads 0. Nuvoton 0x40000000 faults.
- NOT PY32F003: no PY32F003 TSSOP20 pinout has SWDIO 8 / SWCLK 18 / VSS 7 / VDD 9, and its
  0x1FFF0E80 option bytes fault here.
Conclusion: none of N76E003 / HC89 / CH32 / STM8 — it is a 32-bit ARM Cortex-M0+ with an ST-like
flash controller, programmed over SWD; exact vendor/part still to be identified. The N76E003 two-wire header (pins
18/8/4) doubles as the SWD port because this board routes SWDIO/SWCLK/NRST to those pins.
=> For custom firmware: program it with SWD (ST-Link + pyOCD/OpenOCD PY32 pack, or the ESP32 probe).
Flash is locked; a full chip-erase (clears RDP, wipes the stock firmware) is required before writing.
Nothing has been erased yet; the stock firmware is intact and still boots.
Toolchain on hand: arm-none-eabi gcc 14.2, pyOCD 0.46, OpenOCD, SVD/pack fetch TBD for PY32.

## Flash is factory read-protected — we don't read it back (2026-11-08)
The chip ships with read protection on, so the stock firmware can't be read off over SWD. That's fine:
the goal is to blank the chip and load our own firmware, not to keep the stock image. State confirmed
with read-only register checks (nothing erased or written):
- Debug read of flash 0x08000000 -> FAULT (ACK 4); FLASH_OPTR 0x40022020 = 0x00004001.
- Code running from SRAM also can't read flash, and a reset-vector fetch with a debugger attached lands
  in HardFault (xPSR 0x41000003, PC 0xFFFFFFFE) — ordinary STM32F0-style protection behaviour.
- SRAM 0x20000000 and the boot-ROM/info area 0x1FFF0000 read fine.
- An external CMSIS-DAP probe (c251:f001 "CMSIS-DAP_LU") behaves the same; wire SWCLK->pin18,
  SWDIO->pin8, common GND.
Boot check: firmware boots normally, display splash "TUNSEK", fw 26.07.1 (via /dev/video0 camera).
Brand "TUNSEK", PCB silk "BT4-CHN". Chip undamaged, nothing changed.
=> Next step is a full-chip mass erase, which blanks the flash and clears protection as a side effect,
   then we program our own firmware. See the erase plan below.

## IDENTIFIED 2026-11-08: Puya PY32F002B (PY32F002BF15P, TSSOP20)
Datasheet TSSOP20 Pinout1: 4 = PC0/NRST (option-byte selectable GPIO), 7 = VSS, 8 = PB6/SWDIO,
9 = VCC, 18 = PA2/SWCLK -> matches every measurement (SWDIO pull-up, SWCLK pull-down, pin 4 GPIO).
Cortex-M0+, 24 KB flash @0x08000000, 3 KB SRAM, info area 0x1FFF0000-02FF (UID, option bytes
@0x1FFF0080 (16 B), factory config, OTP @0x1FFF0280).
Vendor pack: Puya.PY32F0xx_DFP 1.2.8 (Keil index), PY32F002Bx5 -> flash algo CMSIS/Flash/PY064xx_24.FLM,
option bytes PY064xx_OB.FLM, SVD CMSIS/SVD/PY32F002Bxx.svd. Extracted in
~/.cache/opencode-scratch/py32-pack/x/ (pack SHA-256 bb434a82…b566).
Nothing erased or written yet; stock firmware intact (read-protected).

## Pin configuration of the stock firmware via SWD halt (2026-11-08, captures/swdregs_sweep.txt)
icpprobe `SWDREGS <ms>`: power-on, halt at 3/30/100/160/220/260/290 ms, read registers (read-only).
SWD answers up to 290 ms, not at 320/400 ms (firmware takes PB6/pin 8 at ~300 ms = display start).
Every halt finds the core in HardFault (PC 0xFFFFFFFE, xPSR 0x41000003): with RDP set, debug attach
blocks CPU flash access, so the halt freezes the firmware state at attach time; it cannot resume.
Registers identical for 3..290 ms -> the firmware configures its GPIOs in the first ~3 ms, then
nothing changes until ~300 ms. SPI1/ADC/TIM1/USART1/I2C all at reset (configured later, if used;
TIM14 faults = clock off). RCC IOPENR read 0 (unexplained). All ODR = 0 (all outputs low).
PY32F002B TSSOP20 pin -> port -> mode at <=290 ms (trace net is from the OTHER revision):
 1 PA5 out | 2 PA6 out | 3 PA7 out | 4 PC0 out | 5 PC1 out | 6 PB7 out | 7 VSS | 8 PB6 SWDIO (AF, pull-up)
 9 VCC | 10 PB5 out | 11 PB4 out | 12 PB3 default/analog | 13 PB2 out | 14 PB1 out | 15 PB0 default/analog
 16 PA0 default/analog | 17 PA1 out | 18 PA2 SWCLK (AF, pull-down) | 19 PA3 default/analog | 20 PA4 default/analog
Outputs (all driven low early): 1,2,3,4,5,6,10,11,13,14,17. Untouched/analog: 12,15,16,19,20
(candidates for ADC inputs, or pins set up at ~300 ms, e.g. display SDA). Pin 8 becomes a GPIO
(~10 Hz square, display CS-like) at ~300 ms.
Agreement with the trace: 15 (SW_NEG) and 20 (MUX_Z) analog; display on 8/10/11/19 plausible.
Disagreement: trace pin 6 TEMP (analog) is an output here; 12 and 16 untouched here.
PY32F002B ADC channels (datasheet V1.1 pin table, ~/.cache/opencode-scratch/py32-docs/py32f002b_ds.txt;
PA3/PA4/PC0 confirmed by a second table, PB0/PB1/PA6 from row alignment): TSSOP pin -> channel:
 14 PB1 IN0 | 19 PA3 IN1 | 20 PA4 IN2 | 2 PA6 IN3 | 3 PA7 IN4 | 4 PC0 IN5 | 8 PB6 IN6 | 15 PB0 IN7.
No ADC on pins 1,5,6,10,11,12,13,16,17. => the pins left untouched by the firmware that CAN be analog
are 15 (IN7), 19 (IN1), 20 (IN2): best guess for button ladder / mux output / temperature.
Pins 12 (PB3) and 16 (PA0) are untouched but digital-only -> configured after ~300 ms (inputs?).
Trace pin 6 "TEMP" cannot be analog on this chip (PB7 has no ADC) -> this revision differs there.

## Protection state (2026-11-08, captures/swd_flashregs.txt) — PY32F002B has NO RDP byte
RM (~/.cache/opencode-scratch/py32-docs/py32f002b_rm.txt §4.4/4.6/4.8): protection = SDK area
(SDK_STRT..SDK_END, 2 KB steps; debug cannot read SDK area), WRP (4 KB sectors, 0 = protected, any
protected sector blocks mass erase), BOOT_SIZE Load Flash. Rewriting SDK so STRT > END makes the
hardware mass-erase main flash (incl. Load Flash), then protection is off. No permanent lock level.
Live: FLASH_OPTR 0x4001 (NRST_MODE=1, SWD_MODE=0 -> PC0 GPIO, PB6 SWD; IWDG hardware; BOR off),
FLASH_SDKR 0x00000021 (STRT=1 > END=0 = "invalid" per RM?!), FLASH_BTCR 0, FLASH_WRPR 0 (all sectors
write-protected?!), FLASH_SR 0, FLASH_CR 0xC0000000 (LOCK+OPTLOCK).
Info area via debug: 0x1FFF0000 = BFFF4000 FFDE0021 FFC0003F FFFFFFFF (value/complement pairs like
option bytes), 0x1FFF0080..8F reads FFFFFFFF (RM says option bytes live there). Inconsistent with
the RM -> possibly a PY32F002B variant (PY32F002B-C RM exists). Not yet resolved.
Plan: ESP32 SWDHOLD (halt <300 ms, release lines, keep VDD) + DAPLink/pyOCD with the Puya pack:
1) vendor FLM chip erase, 2) only if blocked: SDKR STRT>END per RM §4.6.1.

## Erase attempts + PuyaProgrammer static analysis (2026-11-08)
pyOCD 0.46 + CMSIS-DAP_LU (c251:f001, wired in parallel: SWCLK pin 18, SWDIO pin 8, GND) + Puya pack
1.2.8 target py32f002bx5, after ESP32 `SWDHOLD 5`: attach works (CPUID, FLASH regs, GPIO read; core in
lockup, DHCSR 0x01080001, no watchdog reset seen in 3 s). `pyocd erase --chip` twice: "flash init
timed out", IPSR=3 (captures/erase1.txt, erase2_debug.txt). FLASH_SR/OPTR/SDKR unchanged -> nothing
was erased; stock firmware intact.
PuyaProgrammer V1.0.0.8 (download.py32.org, ~/.cache/opencode-scratch/puya-programmer/dl/, NOT run):
MFC x64, 6 embedded flash-algorithm blobs (0x00BE0AE0 headers in .rdata/.data), all for the older
PY32F0xx info layout (factory config 0x1FFF0F00); protection model = F0xx RDP 0xAA/0x55. No F002B
support -> not usable as a reference for this chip.

## PuyaProgrammer.exe full static RE (REA/Ghidra 12.1.4, 2026-11-08) — confirmed F0xx-only
Opened PuyaProgrammer.exe (SHA-256 407798e0..fa3d) in Ghidra via REA, static only (never run).
Architecture: MFC x64, 10622 procs, 4496 defined strings, PDB ref PuyaProgrammer.pdb (not shipped).
Transport classes (RTTI): CPuyaISP, CPuyaLink, CPuyaDap. CPuyaDap = CMSIS-DAP over **libusb**
(libusb_* strings present) -> it drives a generic CMSIS-DAP adapter and downloads flash algorithms
to the target SRAM and runs them, i.e. the SAME mechanism as pyOCD. Device vtable methods:
CPuyaDevice::{Init,Uninit,WriteMemory,ReadMemory,ErasePage,EraseSector,EraseChip,Go,WriteOptionBytes}
(the base-class stubs at 0x1400378b0.. just log the name + return 0; real code is in the CPuyaDap
vtable + the embedded FLM blobs).
Embedded flash-algorithm parameter structs in .rdata (5-6 of them, around 0x140246ec8, 0x140247150,
0x140247350, 0x1402475a8, 0x140247738; a copy in .data 0x1402ee310). Struct layout (matches the
FLM InitRccAndFlashParam constant table exactly):
  +00 RCC base 0x40021000 | +08 **config addr 0x1FFF0F00** | +0C FLASH TS base 0x40022100 |
  +10 KEYR key1 0x45670123 | +14 FLASH base 0x40022000 | +18 KEYR key2 0xCDEF89AB |
  +1C 0x00005555 (F0xx RDP/OB disable pattern) | +20 IWDG base 0x40003000 | +24 IWDG reload 0x0FFF
  the option-bytes algo (0x140247150) additionally has OPTKEYR key1 0x08192A3B + key2 0x4C5D6E7F.
DECISIVE: every descriptor's config pointer is **0x1FFF0F00** (old PY32F0xx info-area layout).
Byte search: "00 0f ff 1f" (0x1FFF0F00) = 3 hits; "00 01 ff 1f" (0x1FFF0100, the F002B config page)
= **0 hits**. No device-name strings at all (F002/F003/PY32F0, ascii or UTF-16 = 0 hits); the combo
device list is built from the embedded algo table, which is F0xx-only.
=> PuyaProgrammer 1.0.0.8 has NO PY32F002B support and its F0xx RDP-0xAA/0x55 option-byte model does
not exist on the F002B (which uses SDK protection, RM 4.6.1). Reproducing it verbatim cannot program
our chip. BUT its mechanism (CMSIS-DAP + FLM-in-SRAM + IWDG-reload-to-max during erase) is identical
to what pyOCD already does with the OFFICIAL F002B FLM (Puya pack 1.2.8, PY32F002Bxx_24.FLM).

## Why pyOCD chip-erase timed out (root cause, 2026-11-08) — NOT the vendor tool
The F002B FLM Init() unlocks KEYR (0x45670123/0xCDEF89AB) from SRAM (Table 4-7 "Execute from RAM"
allows erase on non-SDK area -> no fault, unlike a direct debugger KEYR write which DOES fault, see
py32_unlocktest.py: read CR/KEYR OK, write KEYR -> FAULT, because the halted core is in LOCKUP
DHCSR 0x01080001). Init() also reconfigures IWDG to PR=6/RLR=0xFFF (~26 s) when OPTR.IWDG_SW=0
(our OPTR=0x4001 -> hardware IWDG), so the watchdog is not the problem.
The problem: InitRccAndFlashParam reads HSI/flash-timing calibration from the info page 0x1FFF0100,
and on THIS chip page 1 (0x1FFF0100-01FF) reads **all 0xFFFFFFFF** both to the debugger and to code
run from SRAM (captures/sram_inforead1.txt: 0x1FFF0000 and 0x1FFF0200 pages hold real data, only the
0x1FFF0100 page is blank). With blank calibration the FLM programs garbage flash-timing TS registers
and the MER erase never clears BSY -> pyOCD 5 s timeout, IPSR=3. Stock fw still boots (ROM has its own
trim), nothing was erased.
## Boot-from-SRAM bypass also closed (2026-11-08) — BOOT0 is an option byte, not a pin
Idea: boot our stub from SRAM so it runs from a clean reset (no flash fetch, no firmware, fresh flash
controller) and does the KEYR unlock before anything can lock it. BLOCKED: on this chip boot mode is
NOT pin-selectable. The "nBOOT0 pin" wording in the docs is a copy-paste error (F002B docs are buggy);
the real control is the FLASH_BTCR option byte - bit15 nBOOT1, bit14 BOOT0 (L020 RM 4.8.8 / 3.5), where
nBOOT1/BOOT0 = 0/1 = boot-from-SRAM. We read BTCR=0x00000000 (boot from main flash). Switching to SRAM
boot needs an option-byte write => KEYR/OPTKEYR unlock => the sealed gate. No BOOT0 pin exists to force
it. So this bypass depends on the very unlock it was meant to avoid. Every path converges on FLASH_CR.

## PROOF the KEYR unlock is sealed from every source (2026-11-08, icpprobe SWDKEYRAM)
Minimal controlled test settles it. A 44-byte self-contained Thumb stub run FROM SRAM (Thread mode,
all literals in SRAM, zero flash access) that writes progress markers around the FLASH_KEYR unlock:
  started=0x00000001  (marker before KEYR -> stub DID run)
  passed =0xDEAD0002  (marker after KEYR -> NEVER reached; still the pre-fill)
  PC=FFFFFFFE IPSR=3   (HardFault on the first `str key1,[FLASH_KEYR]`)
So a clean CPU-executed write to FLASH_KEYR BUS-FAULTS. Combined with the debugger (AHB-AP) KEYR write
being silently ignored (CR stays 0xC0000000), BOTH and the ONLY two ways to write KEYR are blocked:
- debugger AHB-AP KEYR write  -> ignored (CR unchanged)
- CPU/SRAM-executed KEYR write -> bus fault (HardFault)
The vendor FLM / J-Link / pyOCD / edbg ALL unlock via the CPU-executed (FLM-in-SRAM) KEYR, so they all
fault identically here (this is exactly pyOCD's "flash init timed out", IPSR=3). PY32CubeProgrammer
(extracted ~/.cache/opencode-scratch/py32cube/) is .NET and drives ONLY a real SEGGER J-Link
(JLinkARM.dll; no CMSIS-DAP/ST-Link) and uses the same PY32F002Bxx FLM -> it would bus-fault the same
way even with a J-Link. => FLASH_CR can never be unlocked on this chip over SWD, so no erase / no SDK
rewrite / no RDP regression is reachable. Unrecoverable over SWD, proven at the register level.
Option-byte map (PY32CubeProgrammer MCUDataBase/OptionBytes/P0064.xml): OPTR reset 0x4F55B0AA (RDP low
byte 0xAA=open); NRST_SWD_MODE[14:13]: 0/1=PC0:NRST, 2=PC0:GPIO, 3=PC0:SWD. Ours OPTR=0x4001 -> field=2
= PC0:GPIO (no NRST), RDP low byte != 0xAA = protected.

## Research round 2 (2026-11-08) — authoritative docs + why ours is the unrecoverable case
Authoritative manual is the PY32L020 RM (the F002B RM "has many errors" per Xiamatsu); downloaded
~/.cache/opencode-scratch/py32l020-rm/PY32L020_Reference_Manual_V1.3.{pdf,txt} and
PY32F002B-C_Reference_Manual_V1.0. Findings:
- Debug = standard single SW-DP + AHB-AP (RM 22). NO CTRL-AP/MDM-AP second access port, so there is
  no nRF/Kinetis-style ERASEALL-via-debug-AP that could bypass the core+KEYR. Checked explicitly.
- Protection (RM 4.6) = SDK area + WRP + option-byte write-protection ONLY. No classic multi-level RDP
  with a regression that force-erases without KEYR. The "RDP" edbg uses is just OPTR low byte
  (0xAA = open, else locked); writing it STILL needs the FLASH_KEYR unlock first - the step our chip
  refuses. DBGMCU_IDCODE is loaded from 0x1FFF01F8 at power-on (RM 22.3); ours reads 0 because that
  info page is hidden/blank to the debugger under protection.
- pyOCD FAQ explains our powerup-NAK/connect-under-reset failure verbatim: "on certain devices
  [under-reset] won't work because the reset pin performs a cold reset that also resets debug logic...
  refer to the vendor's reference manual." Our pin4=PC0 is optioned to GPIO (NRST_MODE=1) so there is
  no usable NRST at all.
- EEVblog outcomes decoded: ago58 recovered 6 chips with a WCH-LinkE + an NRST button (pre/under-reset
  timing) - his chips HAD a working NRST. deividAlfa's pyOCD power-race worked on an F002B whose SWD was
  disabled by FIRMWARE (not RDP). Xiamatsu reply #24: the simple "power via SWD / reset on power" 3-wire
  trick that works on F002A/F003/F030 "does NOT work for PY32F002B". Vendor-recommended RDP unlock =
  PY32CubeProgrammer + a REAL SEGGER J-Link (repo Soft/PY32CubeProgrammer + J-Link/Puya.7z); edbg works
  only over a genuine DAP-Link.
ROOT CAUSE (why ours is unrecoverable while others' chips were): every documented success needed either
a working NRST pin (connect-under-reset) or a firmware-only (non-RDP) SWD-pin lock. OUR chip has RDP-
style read protection AND NRST disabled in option bytes (no reset pin), and no second AP - so the
KEYR/option unlock is the only door and it is refused in every reachable state. Only-maybe-left: a real
SEGGER J-Link + PY32CubeProgrammer (vendor flow, untested here; we have no J-Link), or chip replacement.

## Connect-under-reset via pin4 also REFUSED (2026-11-08, icpprobe SWDNRST)
Tested "use NRST before the app boots": ESP32 holds pin4 (PC0) LOW through the VDD power-on (reset
held before the option-byte load / before the app boots), then two variants. (1) NRST held through the
SWD powerup -> `powerup NAK`: holding pin4 low resets the DEBUG power domain too (CDBGPWRUPACK never
comes), so pin4 is a FULL reset here, not a plain GPIO - but you then cannot have the DP alive while the
core is held, which is what connect-under-reset needs. (2) NRST as a reset PULSE through power-on then
released + immediate connect+halt: connects, but DBG_IDCODE=0, OB hidden (FF), FLASH_CR=0xC0000000 =
KEYR unlock still REFUSED (delays 1..20 ms). So connect-under-reset gives nothing the plain power-on
catch didn't. Conclusion unchanged: the KEYR/option unlock is categorically refused on this chip in
every reachable state; pin4 resetting the DP means true connect-under-reset is impossible. Unrecoverable
over SWD with available tools. Nothing erased/written.

## Faithful reproduction of the edbg/power-on-race recovery — REFUSED on this chip (2026-11-08)
Built Xiamatsu's edbg fork (target_puya_py32f002b: ~/.local/share/opencode-tools/edbg-py32/edbg) and
ported its EXACT sequence into icpprobe `SWDRDP [GO] [delay_ms]` (firmware/icpprobe), driven by the
ESP32 so the post-POR catch is DETERMINISTIC (ESP32 owns VDD + SWD; external CMSIS-DAP, HC-LINK and
USB-C all unplugged, confirmed by the user). Sequence per edbg: swd_open(delay)=POR+connect+halt,
enable RCC DBGMCUEN, read DBG_IDCODE + RDP option byte, batch KEYR(45670123/CDEF89AB)+
OPTKEYR(08192A3B/4C5D6E7F)+CR=0, check CR; GO then does RDP regression OPTR.low=0xAA + OPTSTRT +
trigger 0x40022080 + wait BSY + power-cycle + verify.
RESULT (captures/swdrdp_*.txt), tested delays 3/5/8/10/15/20/30/60 ms, with and without
SYSRESETREQ, with DBGMCUEN on, with pin4/PC0 held low during unlock (edbg dap_reset_pin(0) emulation),
HSI confirmed on (RCC_CR=0x500, HSIRDY=1):
  DBG_IDCODE = 0x00000000  (a normal F002B reads 0x20220064; the source 0x1FFF01F8 reads 0xFFFFFFFF to
    the debugger because RDP hides the whole option/config area 0x1FFF0080-01FF; 0x1FFF0200+ is real)
  OB_OPTR[0x1FFF0080] = 0xFFFFFFFF (RDP low byte FF = locked, hidden)
  FLASH_CR = 0xC0000000 (LOCK|OPTLOCK) -> KEYR/OPTKEYR unlock REFUSED in every state tried.
  DBGMCU block 0x40015800.. = all 0.
=> The documented power-on-race + RDP-regression recovery does NOT work here. The debugger flash
unlock is categorically refused and the chip never presents DBG_IDCODE. This is consistent with the
EEVblog warning (SiliconWizard): if SWD/NRST was disabled via OPTION BYTES (ours: NRST_MODE=1 =>
PC0 is GPIO, no hardware NRST) together with RDP, there is "no recoverable way" over SWD - you cannot
hold the core in reset (edbg relies on dap_reset_pin(0) NRST-low during the unlock) and the core
HardFaults on the RDP-gated reset-vector fetch the instant debug attaches, so the regression never
takes. ago58's recovered chips were a DIFFERENT case (SWD pins reconfigured by firmware, NOT RDP).
Remaining long-shots: external edbg power-on race (needs DAP replugged; likely also fails device-match
on DBG_IDCODE=0), boot-from-SRAM via a BOOT0 pin (needs BOOT0 pin id + nBOOT1 option we can't set),
fault injection, or chip replacement. Nothing erased/written; stock firmware intact.

## RECOVERABLE after all — PY32F002B = PY32L020 die, RDP clears by power-on-race mass erase (2026-11-08)
Online research (EEVblog "PY32F002B locked"; github Xiamatsu/py32f002b, IOsetting/py32f0-template #36)
overturns the "impossible" conclusion. User ago58 unlocked all 6 of his locked PY32F002Bs.
Decisive facts:
- The F002B is the SAME DIE as PY32L020; its own RM has many errors (use the PY32L020 RM). It DOES have
  classic RDP level 0/1 despite our RM hiding an RDP byte. Clearing RDP forces a hardware mass erase;
  then a POWER CYCLE reloads option bytes and the part is unlocked.
- Two distinct lock causes: (a) SWD disabled in OPTION BYTES = unrecoverable; (b) SWD still reachable
  but flash RDP-locked and/or firmware reconfigured the SWD pins = RECOVERABLE. Our chip is case (b):
  we read DPIDR/CPUID and halt, so SWD is NOT disabled. OPTR=0x4001 => NRST_MODE=1, SWD_MODE=0 =
  "PC0:GPIO, PB6:SWD" (per Xiamatsu's OB decode: default OB 0x4155BEAA has bit14=0/bit13=1; only
  bit14=1 AND bit13=1 moves SWD off PB6). So SWD stays on PB6/pin8 - good.
- The working method is a POWER-ON RACE: start the erase (pyOCD mass-erase, or Xiamatsu's edbg fork with
  target py32f002b over CMSIS-DAP), and APPLY VDD while the tool is retrying the SWD connect. The tool
  catches the chip in the SWD_DELAY window of Puya SystemInit, before firmware takes the pins, halts,
  and runs the FLM erase. Our SWDHOLD used a fixed delay onto an already-running/HardFaulted core = why
  it failed. pyocd keys: -M under-reset / -M pre-reset (needs NRST wired) — but our NRST (PC0) is GPIO,
  so we rely on the power cycle, not NRST.
- Tools: pyocd 0.46 + Puya.PY32F0xx_DFP.1.2.8.pack (have it); Xiamatsu edbg fork (CMSIS-DAP only; our
  c251:f001 is CMSIS-DAP). edbg cmds: `edbg -t py32f002b -e` erase, `-u` unlock, `-c 1000 -x 10` slow
  clock + 10 ms reset; power-cycle after lock/unlock.
PLAN: external CMSIS-DAP on SWCLK pin18 / SWDIO pin8 / GND; ESP32 controls VDD (GPIO14) and floats the
SWD lines; run the erase tool in a retry loop while the ESP32 cycles VDD to hit the power-on window.

## System region is data-only + protection model identified (2026-11-08, captures/sysmem_full.txt)
Clean re-dump of 0x1FFF0000-0x1FFF03FF (readable; 0x1FFF0400+ faults). Contents are entirely factory
DATA, no executable Thumb code: UID page 0x..0000; option bytes + calibration 0x..0080-01FF read as
all-FF to the debugger yet are valid to hardware (chip boots with OPTR=0x4001, not the blank default
-> the info area is OBL-readable but hidden from debug = read-protection signature); 0x..0200 and
0x..0340-03F0 hold calibration constants, lot/trace codes (ASCII "6794"/"1794") and A5-prefixed lock
markers (FFFFA503, FFFFA5F1). => no trusted ROM routine to borrow for an unlock; last execution-based
avenue closed.
Protection model (consistent, complete): OPTR=0x4001 has bit0 set, a bit the RM lists as Reserved ->
the variant's read-protection enable. It (a) hides the info/option area from debug, (b) gates ALL
main-flash access while debug is attached, (c) is only clearable via an unlock that first needs the
flash controller the protection blocks. No RDP byte in the documented OPTR, no bootloader, no SRAM/ROM
execution context outside the gate. Non-invasive recovery is exhausted. Nothing erased/written.

## No factory bootloader (2026-11-08, py32f002b RM 3.6 / DS 2.3) — BOOT0 recovery ruled out
Checked whether BOOT0 enters a factory ROM UART/system-memory bootloader (the STM32-style recovery
that bypasses the SWD read-protection gate because it runs from ROM). It does NOT exist on the F002B.
Boot modes (nBOOT1/nBOOT0): main flash / SRAM / "Load Flash". The DS says plainly "The Boot loader
program is stored in the Load Flash" = a USER bootloader the user places in a reserved slice of MAIN
flash (0x0800 5000-0x0800 5FFF), not a Puya ROM loader. On this unit BTCR=0 (no Load Flash area) and
main flash is empty/protected, so there is nothing to boot into. SRAM boot would need an option-byte
write (the unlock we can't do) and SRAM code can't unlock KEYR anyway. => no third entry point.

## SWDUNLOCK (reset-vector-catch unlock, 2026-11-08) — the MM32 "reset then erase" idea, ruled out
Added icpprobe `SWDUNLOCK`: catch the core at the reset vector (DEMCR VC_CORERESET + AIRCR
SYSRESETREQ, the software form of an NRST pulse), then attempt the FLASH_KEYR unlock from that clean,
firmware-has-not-run state - the one state never tried before. Result (captures/swdunlock1.txt):
  reset-catch: halted=1 PC=FFFFFFFE IPSR=3
  before: SR=0 CR=C0000000 OPTR=4001 SDKR=21 BTCR=0 WRPR=0
  after KEYR: CR=C0000000  LOCK still set -> unlock refused; nothing written.
Key evidence: out of reset WITH THE DEBUGGER ATTACHED, PC=0xFFFFFFFE / IPSR=3 = the CPU's own reset-
vector fetch from flash FAULTS and it drops into HardFault immediately. So there is no clean execution
state to reach: debug attach gates all flash access (the chip boots fine from flash ONLY when no
debugger is attached, which is why the stock splash shows). The MM32-style "assert reset once, then run
the erase" recovery is structurally impossible here - the CPU cannot execute anything from flash while
we are attached, and the debugger-side KEYR unlock is ignored (CR unchanged). No ROM bootloader = no
third entry. Lockout confirmed from the last untried angle. Nothing erased or written; stock fw intact.

CORRECTION (same day): the "blank 0x1FFF0100 -> BSY never clears" explanation above is NOT supported.
pyOCD reported "flash init timed out" with IPSR=3 = HardFault during the FLM Init, and a direct
debugger write to FLASH_KEYR faults (py32_unlocktest.py). Best-supported reading: the flash
controller rejects the unlock while the chip is in this protected/debug state, so a custom SRAM
routine would fault the same way. Erase on this chip stopped here. Options: blank replacement
PY32F002BF15P for U7 (programs directly over the existing SWD setup), or Puya's supported procedure.

## SRAM test harness + what the flash controller actually refuses (2026-11-08, late)
New harness (because the earlier ad-hoc blobs are gone): `firmware/py32test/*.s` + `build.sh`
(arm-none-eabi-as/ld/objcopy -> raw Thumb .bin with its own vector table at 0x20000000) and
`tools/py32_run.py` (pyOCD loads it, sets VTOR/SP/PC, runs, halts, dumps a labelled result area at
0x20000800). `tools/py32_step.py` single-steps the same blob; `tools/py32_free.py` clears
DHCSR.C_DEBUGEN before the blob runs; `tools/py32_resettest.py` writes KEYR from the debugger bus.
Remember the local pyocd 0.46 lives in the remotev2 venv: `~/Documents/mcu/remotev2/.venv/bin/python3`.

Key finding 1 — the CPU always boots into HardFault under a debugger, so SRAM blobs start with
IPSR=3 and a fault would escalate straight to lockup (PC 0xFFFFFFFE) with no handler and CFSR=0
(ARMv6-M has no useful CFSR fields). Fix: the blob builds a fake exception frame and does a real
`bx 0xFFFFFFF9` to Thread mode before doing anything risky. That works (IPSR read back as 0,
HardFault handler then fires normally and records the faulting PC).

Key finding 2 — from a CPU executing in SRAM the flash controller refuses **everything** that
touches main flash, not just the option bytes (captures: probe/unlock/sweep/keytest runs):
- `ldr` from 0x08000000 (the *non-SDK* first 2 KB!) -> bus error/HardFault at that instruction.
- `str` of KEY1 (0x45670123) to FLASH_KEYR 0x40022008 -> bus error, every time, no matter the state:
  after ESP32 SWDHOLD (POR + halt at 5 ms), after pyOCD `reset_and_halt`, with IPSR=0, with
  DHCSR.C_DEBUGEN cleared to 0 (blob reads DHCSR=0x00000000), HSI on (RCC_CR=0x500).
- Writing KEY2 first (in case the ROM left the key state machine waiting for KEY2) also faults
  immediately -> it is not a half-finished sequence, the register write itself is denied.
- Writes to FLASH_ACR (0x40022000) from the same blob succeed, so the block is not write-locked
  as a whole.
=> exactly RM Table 4-7, column "Debug/Execute from RAM", **SDK area** row (Read/Write/Erase: No).
The chip behaves as if the whole main flash is inside the SDK-protected area, even though
FLASH_SDKR = 0x21. (0x21 does not decode consistently with the RM field layout either ->
F002B variant, same conclusion as before.)
Key finding 3 — from the **debugger** bus (AHB-AP) writes to FLASH_KEYR are accepted silently but do
nothing: CR stays 0xC0000000 (LOCK|OPTLOCK) after a clean key1+key2. So the debug port cannot unlock
either; it just doesn't raise the bus error.
Key finding 4 — the vendor's own FLM does nothing different: disassembled
PY32F002Bxx_24.FLM/PY32F002Bxx_OPT.FLM (pack dir, `f002b24.asm`): Init = str key1,[FLASH+8],
str key2,[FLASH+8], (OPT variant also OPTKEYR +8... +12), ACR<-0, clear SR. Identical to our blob,
which faults. So "Puya's supported procedure" is the same sequence and would fail the same way on
this unit.

Conclusion: the shipped chip is SDK-protected (the vendor protected its own firmware), and every
route that the RM offers to lift that protection (rewrite SDKR with STRT>END -> hardware mass
erase) needs FLASH_CR/OPTKEYR unlocked first, which requires user execution from *flash* -- which
needs flash programming, which needs the unlock. There is no ROM/system-memory UART ISP on the
F002B (RM 3.6 boot modes: main flash / Load Flash / SRAM only), so there is no second entry point.
=> On THIS unit the protection cannot be lifted over SWD. Path forward: replace U7 with a blank
PY32F002BF15P (TSSOP20) and program it with the existing SWD setup (same wiring, pyOCD + Puya pack,
which now works end to end: halt, load SRAM, run, read back).
State left on the board: VDD from the ESP32 (GPIO14) still on -> `esp.py POFF`; chip core left in
lockup, stock firmware untouched (nothing was erased or written at any point today).

## Power-up-under-the-probe unlock attempt (2026-11-08, captures/powerup_erase_045251.txt) — failed
Community procedure for "locked" PY32F002B (EEVblog "PY32F002B locked" reply #25): keep the probe
in a connect-retry loop while the chip gets VDD, so the debugger owns it from the first cycle.
Reproduced exactly with `tools/py32_powerup_erase.sh`: ESP32 `FLOAT`+`POFF`, then a bash loop of
`pyocd erase --chip -t py32f002bx5 --pack <Puya 1.2.8> -f 1m -M halt` (22 attempts, ~0.6 s each),
VDD switched on 1 s into the loop by `PSCOPE 300 6` (the ESP32 powers GPIO14 without touching
SWD). Every attempt connected to the chip and died in "flash init timed out" = the FLM Init HardFault
(the KEYR write is refused), i.e. the same refusal as every other entry path, not a timing problem.
The PW32F002B has no bootloader (RM 3.6: main flash / Load Flash / SRAM only; EEVblog reply #31
confirms "PY32F002B (L020) no bootloader"), so this was the last software entry point.

## Exhaustive lock check, night 2026-11-08 — still locked, USB-C/VDD ruled out
- The whole main flash is denied from SRAM, not part of it: reading 0x08005FFC (top),
  0x08004000, 0x08002000, 0x08001000, 0x08000800, 0x08000000 all bus-error (rd.bin, step 1).
- FLASH_OPTKEYR (0x4002200C) is refused exactly like FLASH_KEYR (opt.bin, fault at step 1).
- VDD is not the cause: 2.9 V (ESP32 GPIO14) and 3.3 V (board's own USB-C) behave identically.
  The "the erase got further with USB-C" reading was a misread of a cycling log: each attempt that
  reaches the chip spends ~5.7 s at "Erasing chip..." and then times out, so tailing the log during
  the loop always shows a freshly started attempt.
- Debug power is not the cause either: blob run with DHCSR.C_DEBUGEN=0 *and* DP CTRL/STAT powered
  down (CDBGPWRUPREQ/CSYSPWRUPREQ cleared) still bus-errors on the KEYR store (py32_nodbg.py).
- Flash is intact: a USB-C power cycle brings the stock UI back every time; the white screen seen
  twice was just the core left halted by a pyOCD session (resume_on_disconnect=False).
=> Locked chip, SDK area covering the whole array; every unlock route needs code executing IN the
non-SDK flash block, which needs the programming we cannot do. Remaining option is a hardware
(VDD glitch on the option-byte load) attack, which is out of scope and may brick the board.
Practical route stays: replace U7 with a blank PY32F002BF15P.

## 2026-11-08: VDD-glitch sweeps on the ESP32 — EXHAUSTED, 0 hits (chip unharmed)
User stop condition: "run glitch sweep, stop when flash readable". Ran 4 sweeps via icpprobe
GLITCH (GPIO14 sinks the 3.3 V rail, USB-C unplugged, then SWD-reads 0x08000000):
  1) t1 50-3000 us, step 25,  dip 10 us   -> all FAULT (ESP32 rebooted at t1=2275, tail lost)
  2) t1 100-3000 us, step 100, dip 500 us -> all FAULT
  3) t1 600-1100 us, step 10,  dip 100 us -> all FAULT
  4) t1 300-760 us,  step 10,  dip 300 us -> all FAULT  (earliest+deepest; opt-byte load is pre-core,
     core activity first seen ~0.74 ms after VDD-on per SCOPE, so window is t1<740 us)
0 "flash OK" in any sweep. After the sweeps SWDID still reads DPIDR 0BC11477 / CPUID 410CC601,
flash 0x08000000 = ACK 4 (protected), FLASH_OPTR 0x00004001 -> nothing erased or written, stock fw intact.
WHY IT CAN'T WORK HERE: an ESP32 GPIO (~40 mA sink) on the 3.3 V rail (LDO output + ~10 uF) can only
brown the rail out slowly (10 uF, 1 V drop @40 mA ~= 250 us) -> a soft brown-out that just restarts POR,
not the sharp sub-us deep dip an option-byte-load fault injection needs. Real glitching needs a crowbar
FET + fast pulse generator (ChipWhisperer-class), out of scope / may brick. Glitch avenue is closed.
=> Confirmed: this unit stays as-is. Custom firmware requires replacing U7 with a blank PY32F002BF15P
and programming it over the same SWD header (pin 18 SWCLK / pin 8 SWDIO).

## 2026-11-08 later: crowbar-FET glitch rig (user-built) — FET works, sweep running
User added a MOSFET crowbar: gate -> ESP32 GPIO9, drain -> MCU VDD (pin9) via low-R wire, source -> GND,
and REMOVED the MCU's local decoupling cap. NO series isolation resistor (not possible without pulling
the chip); trying as-is first. New icpprobe firmware:
  - P_GATE = GPIO9, held low from boot.
  - XGLITCH <t1_us> <width_us>: GPIO14 powers MCU VDD at t=0, after t1_us pulse GPIO9 high width_us
    (crowbar), then SWD-read flash 0x08000000. On flash-OK HIT: stays powered, DUMPS 24KB first (stock
    fw recovery, before any erase), then persist chain (KEYR/OPTKEYR, RDP->0xAA, OPTSTRT, power-cycle verify).
  - GATEHOLD <hold_ms>: read DPIDR, assert gate high and HOLD, read DPIDR again. DECISIVE crowbar test.
GATEHOLD 10ms & 50ms: before DPIDR=0BC11477 (r=1), DURING hold r=0 (no answer) -> "SHORTS OK (chip lost
power while gate high)". So the FET genuinely collapses VDD->GND. Crowbar hardware CONFIRMED working.
glitch_probe.py (tools/): one pass, widths 1..16us x t1 40..824us step8 = 784 shots -> ALL FAULT, 0 noSWD,
0 hits. Short pulses (<=16us) do not disturb the chip at all; it recovers cleanly and stays locked.
Earlier single shots t1=300/600us x width up to 2000us: also all FAULT with chip ALIVE after -> wide
pulses brown-out-and-recover cleanly too (chip re-runs POR, no corruption). So without the series R the
crowbar is all-or-nothing: too short = no dip, wide = clean collapse+recover; the controlled PARTIAL dip
that corrupts the option-byte latch is what the missing series R would provide (matches user's prediction
that a proper rig needs the chip off-board).
Now running tools/glitch_x.py: mid-long widths [24,40,64,100,160,256,400,640,1000,1600]us x t1 fine,
1180 pts/pass (~33 min/pass), forever, stops + captures dump+persist on first flash-OK. If it finds
nothing over many passes, the as-is rig is exhausted -> remove U7 and build the isolated rig (series R +
minimal decap) or swap in a blank PY32F002BF15P.

## 2026-11-08 (evening): is the flash controller writable from the debugger AT ALL? (SWDSEQ/SWDSEQ2/SWDSEQ3)
New icpprobe commands (firmware/icpprobe.ino) to settle it with readback instead of inference:
- `SWDSEQ`  : baseline reads; AP writes of OPTR/SDKR/CR; alt-KEYR at 0x40022004; DBG_IDCODE write.
- `SWDSEQ2` : step-by-step KEYR@08, OPTKEYR@08 and @0C, OPTR@20, SDKR@24 with a full 12-register
              readback after every step (VDD kept on, so no key state is lost between steps).
- `SWDSEQ3` : control battery - same write+readback on SRAM / RCC / GPIOA_ODR / IWDG_PR / DBG / FLASH_ACR /
              FLASH_OPTR / FLASH_TS0 / trigger 0x40022080.
Results (captures/swdseq1.txt, swdseq2_run1.txt, swdseq3.txt):
- SRAM and GPIOA_ODR writes TOOK, FLASH_ACR (0x40022000) write TOOK (1 -> 0). So the debugger bus can
  write memory and at least some flash-controller registers: there is no blanket "debug write" firewall.
- FLASH_OPTR (0x20), FLASH_SDKR (0x24), FLASH_TS0 (0x40022100) writes are dropped (values unchanged).
  Consistent with RM 4.4.2's "option byte / timing registers are gated until OPTLOCK is cleared" - i.e.
  they are locked *because* FLASH_CR is locked, not because of a separate mechanism.
- KEYR (0x08), OPTKEYR (0x0C) are write-only (reads always 0), so no readback can show whether the key
  landed; the verdict has to come from FLASH_CR (0x14), which stays 0xC0000000 (LOCK|OPTLOCK) after the
  exact edbg sequence (KEY1/KEY2 + OPTKEY1/OPTKEY2 + CR=0).
- My earlier one-off "alt KEYR at 0x40022004 changed CR to 0" reading was a stale/ACK-failed read
  (SWDSEQ2 repeats the same writes and CR stays C0000000). The STM32F0-style alternate register layout
  is therefore ruled out - the F002B map (KEYR +08, OPTKEYR +0C, SR +10, CR +14, OPTR +20, SDKR +24) is
  the right one.
- RCC 0x40021018 / DBG 0x40015808 writes "dropped" in SWDSEQ3 are my own address mistakes (RCC_APBENR1 is
  at 0x4002103C per RM 8.6.14, IWDG_PR needs IWDG_KR=0x5555 first); they are NOT evidence of a firewall.
=> Net: the debugger can reach and write the flash controller, but the KEYR/OPTKEYR unlock is refused
exactly like the CPU-executed one (which bus-faults; RM 4.2.3.1 says a wrong key sequence raises a bus
error + HardFault, so the controller does not accept the documented keys on this unit at all). Combined
with the earlier findings (whole array unreadable from debug AND from SRAM = latched "whole flash is SDK
area", while FLASH_SDKR reads 0x21 = "no SDK area") the shipped chip keeps its protection wherever the
unlock is attempted from. Nothing was erased or written by these tests (VDD left off).

## 2026-11-08 late: key-rejection hypothesis tested (SWDKEY / SWDKSEQ, tools/py32_keybrute.py, keypool.py)
- Re-disassembled the SWDKEYRAM stub: it WAS correct (writes 0x45670123 then 0xCDEF89AB to 0x40022008).
  So the CPU-side key write really is refused (bus error, per RM 4.2.3.1 that is the "wrong key" signature).
- New icpprobe commands: SWDKEY <k1> <k2> [<o1> <o2>] (one pair via AP, prints FLASH_CR + a flash read),
  SWDKSEQ (many pairs per attach, SYSRESETREQ between attempts), SWDOBL (does a CR write land at all?).
- Swept 51 structured candidates + all 576 ordered pairs from a 24-constant pool of plausible flash keys
  (ST/Puya/OPTKEY values, byte-swaps, complements, common constants): 0 hits. ~6 candidates/s.
- SWDOBL could not settle "do AP writes to FLASH_CR land": the SRAM counter loop does not run reliably
  from the debugger-resumed HardFault context (counter stays 0), so it is inconclusive, not negative.
- Rate limit: 2^32 / 6 per s ~= 2.3 years, and one wrong sequence needs a reset -> a raw brute force of the
  key word is not reachable with this bit-banged probe. Only structured/known-key dictionaries are viable.

## 2026-11-08 late-2: KEY IS THE BLOCKER, and it cannot be brute-forced here
New probe commands: SWDON / SWDBLOB (upload any Thumb blob to SRAM over serial) / SWDRUN / SWDQ / SWDCHK.
- SWDCHK: DHCSR.S_RESET_ST detects a reset. Control (AIRCR SYSRESETREQ) -> reset_st=1. AP write of
  FLASH_CR <- OBL_LAUNCH -> reset_st=0 = the write did NOT land. So the debug port cannot write the flash
  controller's control register either; only FLASH_ACR (+0x00) is writable from the AP. => ALL earlier
  AP-based "key sweep" results are meaningless: AP writes to KEYR are dropped before they arrive.
- firmware/py32test/{keylat.s,k1.s}: CPU-side tests built with arm-none-eabi and uploaded with SWDBLOB.
  * k1.s (write KEY1=0x45670123 to 0x40022008, marker, then a wrong key): the marker after the FIRST
    store is never written and the core ends in lockup (PC FFFFFFFE, DHCSR 00030003) => 0x45670123 is
    REJECTED by the controller. This is the clean, CPU-path confirmation (RM 4.2.3.1: wrong KEY1 ->
    bus error + HardFault).
  * keylat.s (wrong pair first): same lockup at the first store.
- Consequence: the documented ST/Puya pair is not this die's key, every guess costs a reset (~5/s over this
  probe) and 2^32 guesses would take ~24 years, so a raw brute force is not reachable. 576 structured
  candidate pairs were already tried (26 in the pool x 26 orders): no hit.
- Chip state: untouched (nothing erased/written), stock firmware intact, probe VDD off.

## 2026-11-08 late-3: "erase without unlock" does not exist on this die
firmware/py32test/sdkerase.s (CPU, uploaded with SWDBLOB): write FLASH_SDKR (0x40022024) <- 0x0F
(STRT>END, the RM 4.6.1 mass-erase trigger), read it back, read FLASH_CR, then write the 0x40022080
trigger. Result: SDKR readback still 0x00000021 (write did not land), CR still 0xC0000000, and the
0x40022080 store faults (lockup, PC FFFFFFFE). => FLASH_SDKR is also gated while the controller is
locked, so the "hardware mass-erases when SDK protection is rewritten" path is unreachable.
Erase (MER/PER/PG in FLASH_CR, RM 4.2.3.4 step 2) requires the KEYR unlock first: on this part "erase"
and "unlock" are literally the same gate. Accepting data loss does not help.
Also: RM 4.4.2 says a corrupted option-byte load latches the DEFAULTS, and for the SDK option the default
is SDK_STRT=0, SDK_END=0xB = ALL flash SDK-protected. So the glitch-the-option-byte-load attack can only
make the lock stricter, never remove it -> that sweep strategy was headed the wrong way by design.
