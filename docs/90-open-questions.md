# HC-LINK V5 — open questions

Collected from the drafts in [drafts/](drafts/), deduplicated; questions answered by another draft or by the
firmware/host cross-check were removed (list at the end). Each item names the chapter it belongs to.

## Host side ([10-host-protocol.md](10-host-protocol.md))
1. How HC-Programmer programs OTP/MTP parts: direct `02`/`19` primitives, or NOR image + `42` standalone cycle (with
   calibration, serial numbers, verify)? Needs a capture of a successful OTP/MTP session.
2. Meaning of the OTP/MTP `20 x0..x4` bytes as the host fills them, of the `04 02` states, and of `.dev [PRO_CMD]`.
3. Host/firmware mismatches (§12): which side is intended for FLASH `8a` (data at r[1] vs r[2]) and `84 … 08`
   (one vs two reports); ARM `E3`/`E4`/`E7` reply expectations; OTP `26` with driver 1; `GatFlash`. Possibly HC-PM-only
   code paths.
4. ARM: how `.ini` values reach cfg[0x60]/[0x63] (`EB` p[5]/p[6]) and cfg[0x26] (`E7`).
5. Not decompiled: `CArmIspHidPack`/`CArmIspUsbPack` (ISP over UART/USB, 0x4ae910–0x4b1600), SN/ID auto-increment,
   `[Calibration]` UI paths, the `SWDTckTime` override at 0x441102 (data fits, code not read).

## Driver 0 — HC88/HC89 ([20-flash-hc89.md](20-flash-hc89.md))
6. CTRL (two-wire `84` / JTAG 0x80) bit meanings; STATUS bits other than 1 and 3 (bit 10 = breakpoint?); register
   0x0F / 0x85 (PC?).
7. Real SCK frequency per delay value *d* in two-wire and JTAG mode (≈ 300 kHz measured at d = 7; cycle estimate up
   to ≈ 600 kHz).
8. Why ID 0x736A6815 is skipped; what chip codes 0x16/0x2A/0x2B (slow-byte rule) are.
9. Breakpoint register fields (`FUN_0801decc` arguments) and the 16-bit parity on 24-bit fields — does the target
   check parity?
10. ADC value of `70` bit 7 / `73`: 0x2000081E is never written by visible code (`FUN_0802244c` stores to 0x20000716).
11. A working capture (or a live chip) to confirm the wire protocol end to end — all captured connects failed.

## Driver 2 — ARM ([21-arm-hc32.md](21-arm-hc32.md))
12. Region-descriptor word 1 and words 0x1C+; the 0xF0 "sector" of option areas; fam-4 region end 0x02040000; the
    0x3000–0x3400 window of the external-flash loader.
13. `E6` key set-up and `F9 00` (`FUN_08009b72(0xff)`): purpose.

## Drivers 1/3/5/6 — OTP/MTP ([30-otp-mtp.md](30-otp-mtp.md))
14. Which P2 pin carries PCK; what PB10 low / PA6 high / PA7 input during driver-3 `18` do; which header pin PA6
    reaches (also low during the driver-0 JTAG connect).
15. Real SCK timing of fast and slow frames; setup/hold needs of the chips.
16. Wire commands without a known name: driver 3 0x12/0x05, 0x50/0x01, 0x53/0x02, 0x11/0x0B (USB `00`, `07`–`09`);
    driver 5 0x1B–0x1E; driver 6 0x08, 0x0C–0x0F.
17. Blank state of OTP arrays and of the 4-slot record area; what `05` records and why `06` writes 0.
18. Origin of the entry-key seed (NOR 0x5800 / `18` p[2..3]): per chip, per customer, or derived?
19. Parameter bytes q[18] and CIF 0x7FC; driver 1's NOR header details and calibration algorithm (`FUN_08006928`,
    `FUN_08006c68`); `FUN_0802571c(0)` VDD level (pot 0x40).
20. Whether programming works after the 0x74A0 (verify) entry.

## Driver 4 — RISC-V ([40-riscv-hc32w.md](40-riscv-hc32w.md))
21. Meaning of ISP commands 4 and 7 and of the write "mode" byte; stale r[5..6] operand of USB `15`; standalone return
    codes 1–7.
22. Confirm the attribution and the ISP framing on a real HC32W target.

## Common ([50-common.md](50-common.md))
23. NOR: CRC-16 initial value/reflection; driver-2 header fields 0x27, 0x45, 0x47, 0x49; the 0x2000.. data layout;
    the 512 bytes at 0x1000 read by `main`.
24. Does the bootloader really stay in update mode when the button is held at plug-in (vendor manual)?

## Resolved since the drafts
- Choice ↔ driver ↔ family (host 0x48ce20): 0 FLASH, 1 OTP, 2 ARM, 3 MTP, 4 RISC-V, 5/6 via `[SpecialChips]`.
- HC89 uses driver 0, not driver 2; driver 0 switches on p[0], driver 2 on p[1]; driver 2 ignores p[0] (host sends
  `F2` or `00`).
- `71` fields D–G: p[7] = reset-pin config, p[8..10] ignored by the HC-LINK; `70 n` values decoded (VDD bits 1:0, LED
  bit 3).
- BF6 `A = 00`: `SWDTckTime = 0x00` in its INI.
- Semantics of `81`/`88`/`87`/`86`/`89`/`8a`/`84`/`98`; S1/S2 = `MOV 94h/95h` values; S1/S2 per operation from the
  INI (decrypted, `data/flash-chips.json`).
- ARM `FC`/`FD` = sector / chip erase; `EB` family = `.ini Serial`.
- Driver-0 `12` erase list at 0x18000/0x30000; NOR 0x7FFFF = power-on driver index.
- Reboots: `NVIC_SystemReset`, no watchdog; PC13/PC14 = VPP pot I²C; VPP before VDD in `90`.
