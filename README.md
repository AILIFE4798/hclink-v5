# Holychip HC-LINK V5 — reverse-engineered documentation

The **HC-LINK V5** (Shanghai Holychip / 芯圣电子) is the programmer/debugger for Holychip's HC88/HC89 (8051),
HC15P/HC16P/HC18P (OTP), HC18M/HC18E (MTP), HC32 (ARM) and HC32W (RISC-V) microcontrollers, driven by the Windows tool
HC-Programmer. Nothing about its protocols was published. This repository documents the device so that

1. anyone can **build a compatible programmer with any microcontroller** (emulate the HC-LINK towards
   HC-Programmer), and
2. anyone can **program Holychip chips directly** using the wire-level protocols the HC-LINK speaks.

Everything here comes from the firmware of a real unit (`LINK V1.0.0.14`, bootloader `LINK_IAP V2.00`), live
measurements on that unit, static analysis of HC-Programmer V1.0.5.9 and USB captures of HC-Programmer sessions.
Statements are tagged **[obs]** (observed), **[inf]** (inferred) or **[?]** (unknown).

## Contents

| Chapter | |
|---|---|
| [docs/01-hardware.md](docs/01-hardware.md) | board, MCU, headers, complete pin map, VDD/VPP control, measured voltages, I/O-level behaviour |
| [docs/02-usb-transport.md](docs/02-usb-transport.md) | USB descriptors, 64-byte reports, offline (CMSIS-DAP) vs online mode, ASCII commands, driver selection |
| [docs/03-bootloader.md](docs/03-bootloader.md) | flash layout, update marker, bootloader protocol, firmware update |
| [docs/10-host-protocol.md](docs/10-host-protocol.md) | what HC-Programmer sends per family, capture walk-through, chip-file formats, parameter blocks |
| [docs/20-flash-hc89.md](docs/20-flash-hc89.md) | driver 0: HC88/HC89 two-wire and JTAG protocol, command set, flash algorithms |
| [docs/21-arm-hc32.md](docs/21-arm-hc32.md) | driver 2: HC32 (ARM) over SWD with DAPLink flash algorithms |
| [docs/30-otp-mtp.md](docs/30-otp-mtp.md) | drivers 1/3/5/6: OTP/MTP parts, parameter block, VPP wire protocol, standalone cycle |
| [docs/40-riscv-hc32w.md](docs/40-riscv-hc32w.md) | driver 4: HC32W (RISC-V) UART ISP |
| [docs/50-common.md](docs/50-common.md) | driver slots, main loop, offline programming and NOR map, LEDs, UART bridge, reboots, CMSIS-DAP side |
| [docs/60-chip-parameters.md](docs/60-chip-parameters.md) | per-chip parameters (generated summary tables) |
| [data/](data/) | complete HC-Programmer device database as JSON (`series`, `flash`, `arm`, `riscv`, `otp`, `mtp`), from `tools/chipdb_export.py` |
| [docs/90-open-questions.md](docs/90-open-questions.md) | consolidated open questions |

The drafts in [docs/drafts/](docs/drafts/) are superseded and kept as the evidence trail. Tools in [tools/](tools/).

## The device in one page

- STM32F103RCT6, 8 MHz crystal, ARM **DAPLink**-based firmware with Holychip extensions.
- USB HID 0d29:0204, one interface (#3), 64-byte reports without report ID, EP 0x81 IN / 0x01 OUT.
- **Offline mode** (default): a plain CMSIS-DAP v1 probe (stock DAPLink vendor commands only).
- **Online mode** (`OnLine` / `Choice n`): reports go to one of **seven protocol drivers**, n = HC-Programmer's family
  index: 0 FLASH (HC88/HC89), 1 OTP, 2 ARM, 3 MTP, 4 RISC-V, 5 HC18M003A-type MTP, 6 HC18P123B1-type OTP.
- ASCII commands: `GetVersion`, `GetIapVersion`, `GetUid`, `OnLine`, `OffLine`, `Choice<n>`, `Update`.
- Target header P2: TCK, TMS, TDI, TDO, RST, TX, RX, VDD (3.3 V / 5 V, also the I/O level), VPP
  (≈ 5.5 / 8.5 / 8.9 V), GND. MCU SWD on header P1.
- Offline programming: images in an SPI NOR, started with the button; NOR byte 0x7FFFF picks the driver at power-on.

## Emulating an HC-LINK — checklist

1. Enumerate as 0d29:0204 with the exact HID descriptors in 02-usb-transport.md (interface number 3).
2. Answer the ASCII commands; `GetVersion` must return a version HC-Programmer accepts (`LINK V1.0.0.14`).
3. Track online mode and the selected driver; route binary reports accordingly (driver 2 reads its command from byte 1,
   all others from byte 0).
4. Implement the command set of the driver(s) for the chip family you need (family chapters) and its wire
   protocol, including VDD/VPP sequencing; mind the host/firmware quirks in 10-host-protocol.md §12.
5. Optional: CMSIS-DAP in offline mode, the bootloader (`Update`), NOR-flash offline images.

## Status

| Part | State | Main open items |
|---|---|---|
| Hardware, pins, voltages, USB transport, ASCII commands, bootloader | done | PCK / PA6 header routing |
| Host protocol per family | done for FLASH, ARM, RISC-V; partial for OTP/MTP | OTP/MTP programming flow, host/firmware mismatches |
| Driver 0 (HC88/HC89 two-wire + JTAG) | done (static) | CTRL/STATUS bit meanings, no successful live capture yet |
| Driver 2 (HC32 ARM) | done | descriptor details, `E6`/`F9` purpose |
| Drivers 1/3/5/6 (OTP/MTP, VPP) | partial | unnamed wire commands, key seed origin, driver-1 calibration, timing on a real chip |
| Driver 4 (HC32W RISC-V) | partial | ISP cmds 4/7 and write mode, confirmation on a target |
| Offline images / NOR | partial | CRC parameters, some header fields |

24 open questions: [docs/90-open-questions.md](docs/90-open-questions.md).

## Legal note

This is independent interoperability documentation. The HC-LINK firmware, its bootloader and HC-Programmer are not
included in the repository (`re/` is local-only and ignored). `data/` holds the chip parameters from
HC-Programmer's device files, published as interoperability data:
- FLASH series: the decrypted contents of the encrypted device files. The AES key that protects them is **not**
  included.
- OTP/MTP series: the complete `.cif` parameter images (2 KB each). Besides the 32-byte parameter block they contain
  short per-chip calibration routines (oscillator/LVD trim set-up and trim-write instruction sequences, see
  [docs/30-otp-mtp.md](docs/30-otp-mtp.md) §3.2). Programming a chip needs only the parameter block; calibrating it
  needs the routines.
